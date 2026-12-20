"""CI test guard.

After the freeze point (the commit the test review passed), a frozen test file may not be changed
or deleted unless the owner allowed it. New test files are fine, and so are new lines appended at
the end of a frozen file (new tests), as long as the frozen content above them is untouched.
An AI PR with implementation commits but no freeze point fails: its tests were never reviewed.

An approver's allow comment does not change the PR's commit, so it would not start the guard on
its own; rerun_for_comment, run by the pipeline workflow on that comment, asks GitHub to run the
guard again on the PR's latest commit.
"""

from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git import commit_id, run_git
from vidhi.core.commands import ALLOW_PROTECTED_CHANGE, ALLOW_TEST_CHANGE
from vidhi.core.constants import AI_BUILT_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, CommentReader, GitHub, GitHubError, GuardRuns
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment
from vidhi.core.paths import matches
from vidhi.core.project import Project
from vidhi.core.run_record import read_run_records
from vidhi.core.steps import FREEZE_STEPS

# The project's test guard caller file, whose latest run an allow comment re-runs.
GUARD_CALLER = "vidhi-test-guard.yml"
# The comments that lift a guard, and so need the guard to run again.
ALLOW_WORDS = (ALLOW_TEST_CHANGE.word, ALLOW_PROTECTED_CHANGE.word)


@dataclass(frozen=True)
class GuardResult:
    """Whether the test guard passed, and the message CI prints either way."""

    passed: bool
    message: str


def check_tests(
    repo: Path, project: Project, *, freeze: str | None, head: str, allowed: bool
) -> GuardResult:
    """Fail if a test file frozen at the freeze point was changed or deleted.

    Why: once the lead engineer has reviewed the tests against the ACs, an engineer agent must not
    make code pass by bending the tests. How: no freeze point with implementation present fails (the
    tests were never reviewed); the owner's /allow-test-change passes; otherwise each test file
    changed since the freeze must be new, or have new lines only at its end.
    """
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
    broken: list[str] = []
    for status, path in _changes(repo, freeze, head):
        if not matches(path, project.tests) or status == "A":
            continue
        if status == "M" and _only_appended(repo, freeze, head, path):
            continue
        broken.append(path)
    if broken:
        return GuardResult(False, "Frozen tests changed or deleted: " + ", ".join(broken))
    return GuardResult(True, "No frozen test changed.")


def _changes(repo: Path, freeze: str, head: str) -> list[tuple[str, str]]:
    """(status, path) per file changed since the freeze point. Renames count as delete + add.

    How: -z makes git write each status and each path as its own NUL-terminated field, never
    quoted, so a path with a quote, a tab or a newline comes back exactly as it is. The fields
    then pair up as status, path, status, path.
    """
    out = run_git(repo, "diff", "--name-status", "--no-renames", "-z", freeze, head)
    fields = out.split("\0")[:-1]  # the output ends with a NUL, which leaves one empty field
    return [(status[:1], path) for status, path in zip(fields[::2], fields[1::2], strict=True)]


def _only_appended(repo: Path, freeze: str, head: str, path: str) -> bool:
    """True if the frozen content is an exact prefix of the new file: only new lines at the end.

    Lines inserted anywhere else, even without deleting any (a skip marker, an early return),
    change a frozen test and fail the guard.
    """
    before = run_git(repo, "show", f"{freeze}:{path}")
    after = run_git(repo, "show", f"{head}:{path}")
    # A frozen file without a final newline would let text be added to its last line.
    whole_lines = before == "" or before.endswith("\n")
    return whole_lines and len(after) > len(before) and after.startswith(before)


def check_pr(repo: Path, context: PrContext[GitHub], *, pr: int, base: str) -> GuardResult:
    """Guard an AI-built PR in CI: freeze point from trusted run records, permission from an
    approver (vidhi.config.env.approvers; any of them).

    Why: CI cannot trust a freeze point or an /allow comment that anyone could post, so both are
    read from the PR's comments and kept only from trusted authors.

    How:
    1. a PR without the owner:ai label is not guarded (the owner's own work);
    2. a change to a protected path fails unless the owner commented /allow-protected-change;
    3. the latest freeze point comes from run records posted by trusted accounts;
    4. with no freeze point, a PR that has only scenario or red commits passes (nothing built yet);
       otherwise check_tests runs, with the owner's /allow-test-change as the permission.
    """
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
    allowed = _owner_said(comments, approvers, ALLOW_TEST_CHANGE.word)
    if not freezes:
        if not _implementation_commits(repo, base, pull.head_sha):
            return GuardResult(True, "No implementation commits yet; nothing to guard.")
        return check_tests(repo, project, freeze=None, head=pull.head_sha, allowed=allowed)
    return check_tests(repo, project, freeze=freezes[-1], head=pull.head_sha, allowed=allowed)


def _owner_said(comments: list[Comment], approvers: frozenset[str], command: str) -> bool:
    """Whether an approver posted this command, as the first word of a comment.

    Why: /allow-test-change and /allow-protected-change lift a guard, so only the owner's own
    comment may do it. How: keep comments an approver wrote themselves (vidhi.core.owner: one of the
    approvers' logins and no Claude footer) whose first word is exactly the command. No approvers
    (the variable is unset) match nobody, not even an author with no login, and
    "/allow-test-changes" is not "/allow-test-change".
    """
    return any(
        is_approver_comment(c, approvers) and c.body.split(maxsplit=1)[:1] == [command]
        for c in comments
    )


def _protected_changes(repo: Path, project: Project, base: str, head: str) -> list[str]:
    """The files the PR changes (base to head) that fall under the project's forbidden paths.

    How: both commits are resolved first (so neither can be read as an option); three dots compare
    from where the PR left base, so newer commits on base are not counted as its own; -z gives
    each path unquoted and NUL-terminated, so a quote, tab or newline in a name cannot hide it.
    """
    span = f"{commit_id(repo, base)}...{commit_id(repo, head)}"
    out = run_git(repo, "diff", "--name-only", "--no-renames", "-z", span)
    return [path for path in out.split("\0") if path and matches(path, project.forbidden)]


def _implementation_commits(repo: Path, base: str, head: str) -> bool:
    """True if any commit other than a merge, a `Scenarios:` or a `Red:` commit is on the PR.

    Why: before the test review only scenarios and failing tests exist, so there is nothing a
    frozen test could be protecting yet.
    """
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
    """Run the test guard again on the PR's latest commit after an approver's allow comment.

    Why: the guard reads the allow comments only when it runs, and a comment does not start it,
    so without this the check stays red until the next push.

    How:
    1. only a new comment counts: an edited one never lifts a guard (as for rulings);
    2. the PR must exist and be open (an issue's number is a 404 from GitHub);
    3. the comment's first word must be one of the two allow commands, written by an approver
       themselves (an approver's login and no Claude footer, as the guard itself reads them);
    4. the newest test guard run on the PR's head commit is re-run, as a new attempt of the same
       run, so its check lands on that commit and reads the new comment;
    5. with no such run, a run still going, or a refusal from GitHub, one PR comment says so and
       what to do. Nothing here fails the job: the PR comment is the answer.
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
    problem = _rerun_latest(runs, pull.head_sha)
    if problem:
        github.create_comment(pr, _could_not_rerun(command[0], problem))
        outcome.say(f"Could not run the test guard again: {problem}")
        return outcome
    outcome.say(f"Asked GitHub to run the test guard again on {pull.head_sha[:7]}.")
    return outcome


def _rerun_latest(runs: GuardRuns, head_sha: str) -> str:
    """Re-run the newest test guard run on head_sha; "" when GitHub took it, else why not."""
    run = runs.latest_run(GUARD_CALLER, head_sha)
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
