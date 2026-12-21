"""Starting an architecture review: who may, the report issue, the run, and what is kept.

The review is one team step, `architecture-review`, run by the lead engineer on an issue that is
the report itself. This module creates that issue, runs the step through `run_step` (so the run
record, the model, the turn cap and the guard are the same as for every other step), and then
decides whether what Claude left behind may be shown as the report.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from vidhi.adapters.claude_cli import Claude
from vidhi.adapters.git import commit_id, tracked_files, working_state
from vidhi.core.architecture_report import Expect, check_report, drop_unevidenced, parse_report
from vidhi.core.architecture_review import (
    DRAFT_KIND,
    DRAFT_MARKER,
    REVIEW_KIND,
    defuse_report,
    final_body,
    review_marker,
    source_files,
    unfinished_body,
)
from vidhi.core.constants import ARCHITECTURE_REVIEW_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import ArchitectureGitHub, GitHubError, Issue
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.run_output import LAST_WORDS_PREFIX, last_words, shown_last_words
from vidhi.services.run_step import ClaudeRun, run_step

STEP = "architecture-review"
# A GitHub issue body holds at most 65536 characters; a little room is left for the edit.
MAX_REPORT = 65000
# The project's files the report is written about. Shown in the running issue so the reviewer reads
# the same list the harness checks against.
RUNNING_TEXT = """The architecture review is running. This issue becomes the report when it is done.

- Source files to read: {files}
- Repository: {repository}
- Architecture page: {page} ({present})
- Earlier report: {earlier}
"""


def start_review(
    context: PrContext[ArchitectureGitHub],
    run: ClaudeRun[Claude],
    *,
    actor: str,
    repo: Path,
    on_created: Callable[[int], None] = lambda _number: None,
) -> Outcome:
    """Run an architecture review of the checkout in repo, started by `actor`.

    How:
    1. only an approver may start one; anyone else is refused before anything is created;
    2. count the source files and find the last complete report (its finding ids are what the
       new report must account for);
    3. open the report issue ("running"), then run the step on it (run_step posts the run record
       there: cost, time, model);
    4. judge what is left (_judge); on success the draft becomes the issue body, otherwise the body
       says the review did not finish and why, and the issue is closed;
    5. the draft comment is removed either way, so no partial report stays visible.

    on_created is told the report issue's number as soon as it exists.
    """
    outcome = Outcome()
    github, project = context.github, context.project
    if actor not in context.approvers:
        outcome.warn(
            f"Only approvers can start an architecture review ({actor or 'unknown'} is not one)."
        )
        outcome.code = 1
        return outcome
    files = source_files(tracked_files(repo), project.secrets)
    page_found = (repo / project.architecture_page).is_file()
    earlier = last_complete_report(context)
    number = github.create_issue(
        f"Architecture review {datetime.now(UTC).strftime('%Y-%m-%d')}",
        _running_body(context, len(files), earlier, page_found),
        [ARCHITECTURE_REVIEW_LABEL],
    )
    # Told at once, so the clean-up job knows which issue to close if this run dies.
    on_created(number)
    head, state = commit_id(repo, "HEAD"), working_state(repo)
    reason, ran = _run(context, run, number)
    reason = reason or _tree_problem(repo, head, state)
    draft_id, text = _newest_draft(context, number)
    expect = Expect(
        total=len(files),
        files=frozenset(files),
        has_page=page_found,
        previous=_ids(earlier),
    )
    kept, dropped = drop_unevidenced(text)
    reason = reason or _draft_problem(draft_id, kept, expect)
    previous = earlier.number if earlier else None
    body = ""
    if not reason:
        body = final_body(
            project.id, defuse_report(kept), total=len(files), previous=previous, dropped=dropped
        )
        # Measured on the real body, after the marker, the notes and the defusing are added.
        if len(body) > MAX_REPORT:
            reason = f"the report is too long for a GitHub issue ({len(body)} characters)."
    if reason:
        github.update_issue(number, body=unfinished_body(project.id, reason), close=True)
    else:
        github.update_issue(number, body=body)
    # After the write: if it failed, the draft is still there to read, and the clean-up job closes
    # the issue.
    if draft_id:
        github.delete_comment(draft_id)
    if reason:
        outcome.warn(f"The architecture review did not finish: {reason}")
        if ran is not None:
            # Claude ran, so its last message is the best clue to why no report came of it,
            # masked and capped before it is written anywhere (shown_last_words).
            outcome.warn(shown_last_words(last_words(ran.output), known=ran.known))
        outcome.code = 1
        return outcome
    outcome.say(f"Architecture review: report on issue #{number}.")
    return outcome


def wrong_branch(ref: str, default: str) -> str | None:
    """Why a review may not start from this branch, or None when it may.

    Why: a workflow run by hand can run from any branch, including one a person with write access
    just edited. Only the default branch holds reviewed workflow code, so only it may use the
    agent's key.
    """
    if not default or ref != default:
        return (
            f"An architecture review starts only from the default branch ({default or 'unknown'}), "
            f"not from {ref or 'an unknown ref'}."
        )
    return None


def last_complete_report(context: PrContext[ArchitectureGitHub]) -> Issue | None:
    """The newest report that finished, written by a trusted account, or None for the first review.

    Why trusted only: the review label can be added by anyone who can triage, so a report counts
    only when an account the project trusts wrote its body. A review that did not finish is not
    "the last review", so the next one starts from the one before it.
    """
    for issue in context.github.labeled_issues(ARCHITECTURE_REVIEW_LABEL, "all"):
        if issue.author not in context.trusted or ARCHITECTURE_REVIEW_LABEL not in issue.labels:
            continue
        marks = read_markers(issue.body, kind=REVIEW_KIND, project=context.project.id)
        if marks and marks[0].fields["state"] == "complete":
            return issue
    return None


def post_draft(context: PrContext[ArchitectureGitHub], issue: int, text: str) -> Outcome:
    """Post the reviewer's draft report as a comment on a running report issue.

    Why a command and not `gh issue comment`: the tool guard refuses backticks and some words in a
    shell command, which a Markdown report is full of. The draft is posted by the harness as the
    agent, and only on a report issue that a trusted account opened and that is still running.
    """
    outcome = Outcome()
    found = context.github.issue(issue)
    marks = read_markers(found.body, kind=REVIEW_KIND, project=context.project.id)
    running = bool(marks) and marks[0].fields["state"] == "running"
    if not running or found.author not in context.trusted:
        outcome.warn(f"Issue {issue} is not a running architecture review of this project.")
        outcome.code = 1
        return outcome
    marker = DRAFT_MARKER.format(project=context.project.id)
    context.github.create_comment(issue, f"{marker}\n{text.strip()}")
    outcome.say(f"Draft report posted on issue #{issue}.")
    return outcome


def fail_unfinished(context: PrContext[ArchitectureGitHub], issue: int, reason: str) -> Outcome:
    """Mark a report issue as not finished, for the job that cleans up after a run that died.

    A report that is already complete is left alone: the run may have died after finishing.
    """
    outcome = Outcome()
    found = context.github.issue(issue)
    marks = read_markers(found.body, kind=REVIEW_KIND, project=context.project.id)
    if marks and marks[0].fields["state"] == "running" and found.author in context.trusted:
        context.github.update_issue(
            issue, body=unfinished_body(context.project.id, reason), close=True
        )
        outcome.say(f"Issue #{issue} marked as not finished.")
    return outcome


def _running_body(
    context: PrContext[ArchitectureGitHub], total: int, earlier: Issue | None, page: bool
) -> str:
    """The issue's text while the review runs: what the reviewer must read and compare with."""
    project = context.project
    marker = review_marker(
        project.id, "running", files=total, previous=earlier.number if earlier else None
    )
    text = RUNNING_TEXT.format(
        files=total,
        repository=project.repository,
        page=project.architecture_page,
        present="present" if page else "missing",
        earlier=f"#{earlier.number}" if earlier else "none",
    )
    return f"{marker}\n{text}"


@dataclass(frozen=True)
class _Ran:
    """What Claude printed in the review run, and the run's own tokens, to mask in it."""

    output: str
    known: tuple[str, ...]


def _run(
    context: PrContext[ArchitectureGitHub], run: ClaudeRun[Claude], number: int
) -> tuple[str, _Ran | None]:
    """Run the step on the report issue; the reason it failed ("" when it ended normally), and
    what Claude printed (None when it never started), to show the team's last message from it.

    How: the run's Claude runner is wrapped by one that also keeps its output and its tokens. The
    reason is the step's own last error line, not the last message the step adds after it.
    """
    ran: list[_Ran] = []

    def remembering(command: list[str], env: dict[str, str]) -> str:
        """Run Claude as the step would, and keep its output and the run's tokens."""
        output = run.claude(command, env)
        known = tuple(env[name] for name in ("GH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN") if name in env)
        ran.append(_Ran(output, known))
        return output

    try:
        stepped = run_step(STEP, number, context, replace(run, claude=remembering))
    except GitHubError as error:
        return f"GitHub failed during the run: {error}", (ran[-1] if ran else None)
    last = ran[-1] if ran else None
    if stepped.code:
        lines = [
            line.text
            for line in stepped.lines
            if line.error and not line.text.startswith(LAST_WORDS_PREFIX)
        ]
        return "the run failed (" + (lines[-1] if lines else "no message") + ")", last
    return "", last


def _tree_problem(repo: Path, head: str, state: str) -> str:
    """Why the review broke its read-only promise, or "": a changed file or a new commit.

    Why check: the guard stops a role's tool calls, but only this check proves nothing changed.
    """
    if working_state(repo) != state:
        return "it changed files in the checkout, which a review must never do."
    if commit_id(repo, "HEAD") != head:
        return "it made a commit, which a review must never do."
    return ""


def _newest_draft(context: PrContext[ArchitectureGitHub], number: int) -> tuple[int, str]:
    """The id and text of the newest draft comment a trusted account posted, (0, "") if none."""
    drafts = [
        comment
        for comment in context.github.comments(number)
        if comment.author in context.trusted
        and read_markers(comment.body, kind=DRAFT_KIND, project=context.project.id)
    ]
    if not drafts:
        return 0, ""
    newest = max(drafts, key=lambda comment: comment.id)
    text = "\n".join(
        line for line in newest.body.splitlines() if not line.startswith("<!-- harness-")
    )
    return newest.id, text


def _draft_problem(draft_id: int, text: str, expect: Expect) -> str:
    """Why the draft cannot be the report, or "" when it can."""
    if not draft_id:
        return "no report was posted by the reviewer."
    problems = check_report(parse_report(text), expect)
    if problems:
        return "the report was incomplete: " + " ".join(problems)
    return ""


def _ids(report: Issue | None) -> tuple[str, ...]:
    """The finding ids of an earlier report, in order; none for the first review."""
    if report is None:
        return ()
    return tuple(finding.id for finding in parse_report(report.body).findings)
