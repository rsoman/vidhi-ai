"""Starts an architecture review: the report issue, the run and what is kept."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from vidhi.adapters.claude_cli import Claude
from vidhi.adapters.git import commit_id, tracked_files, working_state
from vidhi.config.env import environment
from vidhi.core.architecture_report import (
    Expect,
    check_report,
    drop_unevidenced,
    files_not_read,
    parse_report,
    verdict_note,
    without_plain_words,
)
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
from vidhi.services.run_step import ClaudeRun, run_step
from vidhi.services.sign_in import run_sign_in

STEP = "architecture-review"
# A GitHub issue body holds at most 65536 characters; a little room is left for the edit.
MAX_REPORT = 65000
# Left free in a refused report's issue for the marker, the reasons and the heading.
REFUSED_ROOM = 5000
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
    """Run an architecture review. Only an approver may start one, and no half-written report is
    left visible.
    """
    outcome = Outcome()
    github, project = context.github, context.project
    if actor not in context.approvers:
        outcome.warn(
            f"Only approvers can start an architecture review ({actor or 'unknown'} is not one)."
        )
        outcome.code = 1
        return outcome
    signed = run_sign_in(environment())
    if signed.problem:
        outcome.warn(signed.problem)
        outcome.code = 1
        return outcome
    run = replace(run, sign_in=signed)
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
    reason, last_message = _run(context, run, number)
    reason = reason or _tree_problem(repo, head, state)
    draft_id, text = _newest_draft(context, number)
    expect = Expect(
        total=len(files),
        files=frozenset(files),
        has_page=page_found,
        previous=_ids(earlier),
    )
    kept, dropped = drop_unevidenced(text)
    # Only a report the harness itself refused is shown; a run that failed or changed files is not.
    shown = "" if reason or not draft_id else text
    reason = reason or _draft_problem(draft_id, kept, expect)
    previous = earlier.number if earlier else None
    body = ""
    if not reason:
        body = _report_body(project.id, kept, expect, previous, dropped)
        # The plain words only help later, so they go first when the report is too long.
        if len(body) > MAX_REPORT:
            body = _report_body(project.id, without_plain_words(kept), expect, previous, dropped)
        # Measured on the real body, after the marker, the notes and the defusing are added.
        if len(body) > MAX_REPORT:
            reason = f"the report is too long for a GitHub issue ({len(body)} characters)."
    if reason:
        refused = _fit(defuse_report(shown)) if shown else ""
        github.update_issue(number, body=unfinished_body(project.id, reason, refused), close=True)
    else:
        github.update_issue(number, body=body)
    # After the write: if it failed, the draft is still there to read, and the clean-up job closes
    # the issue.
    if draft_id:
        github.delete_comment(draft_id)
    if reason:
        outcome.warn(f"The architecture review did not finish: {reason}")
        # With a posted report the reason says it all; the last message would only mislead.
        if last_message and not shown:
            outcome.warn(last_message)
        outcome.code = 1
        return outcome
    outcome.say(f"Architecture review: report on issue #{number}.")
    return outcome


def wrong_branch(ref: str, default: str) -> str | None:
    """Why a review may not start from this branch, or None. Only the default branch may use the
    agent's key.
    """
    if not default or ref != default:
        return (
            f"An architecture review starts only from the default branch ({default or 'unknown'}), "
            f"not from {ref or 'an unknown ref'}."
        )
    return None


def last_complete_report(context: PrContext[ArchitectureGitHub]) -> Issue | None:
    """The newest finished report written by a trusted account, or None."""
    for issue in context.github.labeled_issues(ARCHITECTURE_REVIEW_LABEL, "all"):
        if issue.author not in context.trusted or ARCHITECTURE_REVIEW_LABEL not in issue.labels:
            continue
        marks = read_markers(issue.body, kind=REVIEW_KIND, project=context.project.id)
        if marks and marks[0].fields["state"] == "complete":
            return issue
    return None


def post_draft(context: PrContext[ArchitectureGitHub], issue: int, text: str) -> Outcome:
    """Post the reviewer's draft on a running report issue. The guard blocks the reviewer from
    posting long text itself.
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
    """Mark a report as not finished when its run died."""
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


def _run(
    context: PrContext[ArchitectureGitHub], run: ClaudeRun[Claude], number: int
) -> tuple[str, str]:
    """Run the review on the report issue. Return why it failed ("" if it ended normally) and
    what the team said last."""
    try:
        stepped = run_step(STEP, number, context, run)
    except GitHubError as error:
        return f"GitHub failed during the run: {error}", ""
    if stepped.code == 0:
        return "", stepped.last_message
    errors = [line.text for line in stepped.lines if line.error]
    reason = errors[0] if errors else "no message"
    return f"the run failed ({reason})", stepped.last_message


def _tree_problem(repo: Path, head: str, state: str) -> str:
    """Why the review changed something it should only read, or ""."""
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


def _report_body(
    project: str, report: str, expect: Expect, previous: int | None, dropped: list[str]
) -> str:
    """The issue body for this report text."""
    note = verdict_note(parse_report(report))
    return final_body(
        project,
        defuse_report(report) + (f"\n\n{note}" if note else ""),
        total=expect.total,
        previous=previous,
        dropped=dropped,
        not_read=files_not_read(parse_report(report), expect),
    )


def _fit(text: str) -> str:
    """A refused report cut short, with a note, so the issue body stays under GitHub's limit."""
    room = MAX_REPORT - REFUSED_ROOM
    if len(text) <= room:
        return text
    return text[:room] + "\n\n(The refused report was cut short to fit in the issue.)"


def _draft_problem(draft_id: int, text: str, expect: Expect) -> str:
    """Why the draft cannot be the report, or "" when it can."""
    if not draft_id:
        return "no report was posted by the reviewer."
    problems = check_report(parse_report(text), expect)
    if problems:
        return "the report was incomplete:\n" + "\n".join(f"- {problem}" for problem in problems)
    return ""


def _ids(report: Issue | None) -> tuple[str, ...]:
    """The finding ids of an earlier report, in order; none for the first review."""
    if report is None:
        return ()
    return tuple(finding.id for finding in parse_report(report.body).findings)
