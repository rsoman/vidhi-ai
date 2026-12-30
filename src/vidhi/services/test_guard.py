"""CI test guard: after the test review, a test may not be changed or deleted unless the owner
allows it. New tests may be added at the end.
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git import commit_id, run_git
from vidhi.core.commands import ALLOW_PROTECTED_CHANGE, ALLOW_TEST_CHANGE
from vidhi.core.constants import AI_BUILT_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import (
    Comment,
    CommentReader,
    GitHub,
    GitHubError,
    GuardRuns,
    PullRequest,
    WorkflowRun,
)
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment
from vidhi.core.paths import matches
from vidhi.core.project import Project
from vidhi.core.run_record import read_run_records
from vidhi.core.steps import FREEZE_STEPS
from vidhi.core.team_message import working, your_turn
from vidhi.services.team_post import post_team
from vidhi.services.test_dispute import disputes_of

# The project's test guard caller file, whose latest run an allow comment re-runs.
GUARD_CALLER = "vidhi-test-guard.yml"
# The comments that lift a guard, and so need the guard to run again.
ALLOW_WORDS = (ALLOW_TEST_CHANGE.word, ALLOW_PROTECTED_CHANGE.word)
NO_GUARD = "Recorded. This project does not run the test guard, so there is no check to repeat."


@dataclass(frozen=True)
class GuardResult:
    """Whether the test guard passed, and the message CI prints either way."""

    passed: bool
    message: str


# Exempt from the argument limit: each is named at the call.
def check_tests(  # noqa: PLR0913
    repo: Path,
    project: Project,
    *,
    freeze: str | None,
    head: str,
    allowed: bool,
    excused: frozenset[str] = frozenset(),
    base: str = "",
) -> GuardResult:
    """Fail if a reviewed test file was changed or deleted. excused are the files the owner let
    the team change; base is the default branch, whose own changes do not count."""
    if freeze is None:
        return GuardResult(False, "Implementation commits but no freeze point: tests not reviewed.")
    if allowed:
        return GuardResult(True, "The owner allowed test changes (/allow-test-change).")
    try:
        # The freeze point comes from a PR comment: resolve it before git sees it, so a value
        # such as "--output=x" is refused instead of read as an option.
        freeze, head = commit_id(repo, freeze), commit_id(repo, head)
    except ValueError as error:
        return GuardResult(False, f"Freeze point unusable: {error}.")
    broken = _broken(repo, project, freeze, head)
    if base:
        # The reviewed commit and the default branch together are what the files should be. Where
        # the two conflict, only the reviewed commit counts.
        merged, conflicts = _merge_of(repo, freeze, head, base)
        clean = [p for p in _broken(repo, project, merged, head) if p not in conflicts]
        broken = [*clean, *(p for p in broken if p in conflicts)]
    broken = [path for path in broken if path not in excused]
    if broken:
        return GuardResult(False, "Frozen tests changed or deleted: " + ", ".join(broken))
    return GuardResult(True, "No frozen test changed.")


def _broken(repo: Path, project: Project, before: str, head: str) -> list[str]:
    """The test files that changed or went since this commit or tree, tests added at the end
    aside."""
    return [
        path
        for status, path in _changes(repo, before, head)
        if matches(path, project.tests)
        and status != "A"
        and not (status == "M" and _only_appended(repo, before, head, path))
    ]


def _merge_of(repo: Path, freeze: str, head: str, base: str) -> tuple[str, frozenset[str]]:
    """What git makes of the reviewed commit and the default branch as far as the PR has merged
    it: the files as a tree, and the paths that conflict."""
    taken = run_git(repo, "merge-base", head, commit_id(repo, base)).strip()
    try:
        out = run_git(
            repo,
            "merge-tree",
            "--write-tree",
            "--name-only",
            "--no-messages",
            "-z",
            freeze,
            taken,
        )
    except subprocess.CalledProcessError as error:
        if error.returncode != 1:
            raise
        out = str(error.output)
    tree, *conflicts = [part for part in out.split("\0") if part]
    return tree, frozenset(conflicts)


def _changes(repo: Path, freeze: str, head: str) -> list[tuple[str, str]]:
    """The status and path of each file changed since the test review. A rename counts as a delete
    and an add.
    """
    out = run_git(repo, "diff", "--name-status", "--no-renames", "-z", freeze, head)
    fields = out.split("\0")[:-1]  # the output ends with a NUL, which leaves one empty field
    return [(status[:1], path) for status, path in zip(fields[::2], fields[1::2], strict=True)]


def _only_appended(repo: Path, freeze: str, head: str, path: str) -> bool:
    """Whether the old content is unchanged and lines were only added at the end."""
    before = run_git(repo, "show", f"{freeze}:{path}")
    after = run_git(repo, "show", f"{head}:{path}")
    # A frozen file without a final newline would let text be added to its last line.
    whole_lines = before == "" or before.endswith("\n")
    return whole_lines and len(after) > len(before) and after.startswith(before)


def check_pr(repo: Path, context: PrContext[GitHub], *, pr: int, base: str) -> GuardResult:
    """Guard an AI-built PR in CI, believing only trusted records and the owner's own permission."""
    github, project, approvers = context.github, context.project, context.approvers
    pull = github.pull_request(pr)
    if AI_BUILT_LABEL not in pull.labels:
        return GuardResult(True, "Not an AI-built PR (no owner:ai label); not guarded.")
    comments = github.comments(pr)
    protected = _protected_changes(repo, project, base, pull.head_sha)
    if protected and not _owner_said(comments, approvers, ALLOW_PROTECTED_CHANGE.word):
        return GuardResult(
            False,
            "AI-built PR changes protected paths: "
            + ", ".join(protected)
            + ". The owner can allow it with /allow-protected-change.",
        )
    records = read_run_records(comments, project=project.id, trusted=context.trusted)
    # Only a clean test review (or bug check) sets a freeze point; a freeze field on any other
    # record is ignored.
    freezes = [
        str(r.fields["freeze"])
        for r in records
        if "freeze" in r.fields and r.fields["step"] in FREEZE_STEPS and r.fields["outcome"] == "ok"
    ]
    disputes = disputes_of(context, comments)
    allowed = disputes.all_allowed
    if not freezes:
        if not _implementation_commits(repo, base, pull.head_sha):
            return GuardResult(True, "No implementation commits yet; nothing to guard.")
        return check_tests(repo, project, freeze=None, head=pull.head_sha, allowed=allowed)
    return check_tests(
        repo,
        project,
        freeze=freezes[-1],
        head=pull.head_sha,
        allowed=allowed,
        excused=disputes.excused,
        base=base,
    )


def _owner_said(comments: list[Comment], approvers: frozenset[str], command: str) -> bool:
    """Whether an approver wrote this command as the first word of a comment."""
    return any(
        is_approver_comment(c, approvers) and c.body.split(maxsplit=1)[:1] == [command]
        for c in comments
    )


def _protected_changes(repo: Path, project: Project, base: str, head: str) -> list[str]:
    """The changed files that no role may change."""
    span = f"{commit_id(repo, base)}...{commit_id(repo, head)}"
    out = run_git(repo, "diff", "--name-only", "--no-renames", "-z", span)
    return [path for path in out.split("\0") if path and matches(path, project.forbidden)]


def _implementation_commits(repo: Path, base: str, head: str) -> bool:
    """Whether the PR has any commit beyond scenarios and failing tests."""
    subjects = run_git(repo, "log", "--no-merges", "--format=%s", f"{base}..{head}").splitlines()
    return any(not s.startswith(("Scenarios:", "Red:")) for s in subjects)


# Exempt from the argument limit: two clients, the approvers and the comment event's three
# fields, each named at the call.
def rerun_for_comment(  # noqa: PLR0913
    github: CommentReader,
    runs: GuardRuns,
    approvers: frozenset[str],
    *,
    pr: int,
    comment_id: int,
    action: str,
) -> Outcome:
    """Run the test guard again after an approver's allow comment, because a comment does not start
    it.
    """
    outcome = Outcome()
    if action != "created":
        outcome.say("Only a new comment runs the test guard again; this one was edited.")
        return outcome
    try:
        pull = github.pull_request(pr)
    except GitHubError as error:
        if error.status != 404:
            raise
        outcome.say(f"#{pr} is not a pull request; nothing to run.")
        return outcome
    if pull.state != "open":
        outcome.say(f"PR #{pr} is not open; the test guard is not run again.")
        return outcome
    comment = github.comment(comment_id)
    command = comment.body.split(maxsplit=1)[:1]
    if not command or command[0] not in ALLOW_WORDS:
        outcome.say("Not an allow comment; nothing to run.")
        return outcome
    if not is_approver_comment(comment, approvers):
        outcome.say(f"{command[0]} was not written by an approver; the test guard is not run.")
        return outcome
    run = runs.latest_run(GUARD_CALLER, pull.head_sha)
    if run is None and _has_no_guard(github, pull):
        post_team(github, pr, working(NO_GUARD))
        outcome.say(NO_GUARD)
        return outcome
    problem = _rerun_latest(runs, run, pull.head_sha)
    if problem:
        post_team(github, pr, your_turn(_could_not_rerun(command[0], problem)))
        outcome.say(f"Could not run the test guard again: {problem}")
        return outcome
    outcome.say(f"Asked GitHub to run the test guard again on {pull.head_sha[:7]}.")
    return outcome


def _has_no_guard(github: CommentReader, pull: PullRequest) -> bool:
    """Whether the project has no test guard workflow, so there is no check to repeat."""
    return github.file_text(f".github/workflows/{GUARD_CALLER}", pull.head_sha) is None


def _rerun_latest(runs: GuardRuns, run: WorkflowRun | None, head_sha: str) -> str:
    """Re-run the newest test guard run on head_sha; "" when GitHub took it, else why not."""
    if run is None:
        return f"no {GUARD_CALLER} run exists on the latest commit ({head_sha[:7]})"
    if run.status != "completed":
        # GitHub refuses to re-run a run that has not finished.
        return "the test guard is still running on the latest commit"
    try:
        runs.rerun(run.id)
    except GitHubError as error:
        return f"GitHub refused the re-run ({error})"
    return ""


def _could_not_rerun(command: str, problem: str) -> str:
    """The PR comment for a re-run that could not happen: what went wrong and what to do."""
    return (
        f"Your `{command}` is recorded, but vidhi could not run the test guard again: {problem}. "
        "When the test guard check has finished, press Re-run on it in the PR's checks, or push "
        "again; the guard then reads your comment."
    )
