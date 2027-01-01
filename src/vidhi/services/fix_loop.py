"""Stops a fix loop: checks that a bug test proves the fix, and notices undone or repeated work."""

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git import add_worktree, commit_id, diff_text, lines, run_git
from vidhi.core.commands import FIX, is_command
from vidhi.core.constants import STUCK_LABEL
from vidhi.core.context import PrContext
from vidhi.core.fix_proof import after_problem, failed_before
from vidhi.core.gap import gap_standing
from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import Finding, Ledger
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment
from vidhi.core.project import Project, Runner
from vidhi.core.replan import revisions_after_tests
from vidhi.core.round_limit import fix_unused
from vidhi.core.steps import MAX_FIX_ROUNDS, UNTOLD_STEPS
from vidhi.core.team_message import working
from vidhi.core.test_files import kind_for
from vidhi.services.check_scope import notice_for
from vidhi.services.choices import choice_notice
from vidhi.services.team_post import post_team
from vidhi.services.test_dispute import disputes_of
from vidhi.services.test_runner import CheckRun
from vidhi.services.test_settings import SettingsForTestsError, settings_for_tests


@dataclass(frozen=True)
class CheckResult:
    """Whether a loop-stop check passed, and the message posted either way."""

    passed: bool
    message: str


# Allowed to be long: kept as one sequence, so each safety check stays next to the write it
# protects.
def check_regression(  # noqa: C901
    repo: Path, project: Project, *, fix_sha: str, test_path: str
) -> CheckResult:
    """Prove a bug fix: its new test must fail before the fix and pass after it. Both runs use
    separate copies of the code.
    """
    parts = Path(test_path).parts
    if Path(test_path).is_absolute() or ".." in parts:
        return CheckResult(False, f"Test path must stay inside the repository: {test_path}")
    found = _runner_for(project, test_path)
    if isinstance(found, str):
        return CheckResult(False, found)
    project, runner = found
    try:
        fix_sha = _commit_id(repo, fix_sha)
    except ValueError as error:
        return CheckResult(False, str(error))
    try:
        run_git(repo, "rev-parse", "--verify", "-q", f"{fix_sha}^")
        # A fix made by hand may come without its test, which is then added in a later commit.
        fixed = fix_sha if _holds(repo, fix_sha, test_path) else _commit_id(repo, "HEAD")
        test_source = run_git(repo, "show", f"{fixed}:{test_path}")
    except subprocess.CalledProcessError:
        return CheckResult(
            False, f"{test_path} is not in the fix commit {fix_sha}, or that commit has no parent"
        )
    # ls-tree prints "<mode> <type> <id>\t<path>"; 100644 and 100755 are regular files, 120000 is
    # a symlink.
    mode = run_git(repo, "ls-tree", fixed, "--", test_path).split(" ", 1)[0]
    if mode not in ("100644", "100755"):
        return CheckResult(False, f"{test_path} must be a regular file in the fix commit")
    with CheckRun(image=project.test_image) as check, tempfile.TemporaryDirectory() as folder:
        before = Path(folder) / "before"
        add_worktree(repo, before, f"{fix_sha}^")
        try:
            target = before / test_path
            # Checked first: even creating a folder through a link would write outside the copy.
            if not _no_symlink_on_the_way(before, test_path):
                return CheckResult(
                    False, f"{test_path} leads outside the repository in the commit before the fix"
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            # Encoded the way run_git decoded it, so the copy holds the commit's exact bytes.
            target.write_bytes(test_source.encode("utf-8", errors="surrogateescape"))
            if not _runs_in(runner, test_path):
                return CheckResult(
                    False,
                    f"Runner folder {runner.cwd} does not hold {test_path}; check [[runners]] "
                    "in the project settings",
                )
            old = failed_before(check.run(before, runner, test_path), runner, test_path)
            if old.problem:
                return CheckResult(False, old.problem)
        finally:
            run_git(repo, "worktree", "remove", "--force", str(before))
            shutil.rmtree(before, ignore_errors=True)
        after = Path(folder) / "after"
        add_worktree(repo, after, fixed)
        try:
            if not _no_symlink_on_the_way(after, test_path):
                return CheckResult(
                    False, f"{test_path} leads outside the repository in the fix commit"
                )
            run = check.run(after, runner, test_path)
            problem = after_problem(run, runner, test_path, old.names)
            if problem:
                return CheckResult(False, problem)
        finally:
            run_git(repo, "worktree", "remove", "--force", str(after))
    return CheckResult(True, f"{test_path} failed before the fix and passes after it")


def _runner_for(project: Project, test_path: str) -> tuple[Project, Runner] | str:
    """The settings and the runner the proof runs by, or why there is none."""
    try:
        settings = settings_for_tests(project)
    except SettingsForTestsError as error:
        return str(error)
    runner = kind_for(test_path, settings.runners)
    if runner is None:
        return f"No test runner in the project settings for {test_path}"
    return settings, runner


def _holds(repo: Path, commit: str, test_path: str) -> bool:
    """Whether the commit has the test file."""
    return bool(run_git(repo, "ls-tree", commit, "--", test_path).strip())


def _no_symlink_on_the_way(checkout: Path, test_path: str) -> bool:
    """Whether no folder or file on the path is a link, which could point anywhere on the disk."""
    current = checkout
    for part in Path(test_path).parts:
        current = current / part
        if current.is_symlink():
            return False
    return True


def _runs_in(runner: Runner, test_path: str) -> bool:
    """Whether the test file sits inside the runner's working folder, so the run can name it
    relative to that folder. A settings mistake then gives a clear result instead of a ValueError.
    """
    folder = Path(runner.cwd).parts
    return Path(test_path).parts[: len(folder)] == folder


def find_reverts(repo: Path, fix_shas: list[str]) -> str | None:
    """The lines the latest fix removed that an earlier fix had added, which means the work is going
    round in circles.
    """
    if len(fix_shas) < 2:
        return None
    fix_shas = [_commit_id(repo, sha) for sha in fix_shas]
    added_before: set[tuple[str, str]] = set()
    for sha in fix_shas[:-1]:
        added, _ = _changed_lines(repo, sha)
        added_before |= added
    _, removed_now = _changed_lines(repo, fix_shas[-1])
    reverted = sorted(added_before & removed_now)
    if not reverted:
        return None
    lines = "; ".join(f"{file}: {text}" for file, text in reverted)
    return f"Fix {fix_shas[-1][:7]} undoes an earlier fix in this PR ({lines})."


def _changed_lines(repo: Path, sha: str) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    """The lines one commit added and removed, ignoring blank lines and indentation."""
    added: set[tuple[str, str]] = set()
    removed: set[tuple[str, str]] = set()
    for line in lines(diff_text(repo, f"{sha}^", sha)):
        text = line.text.strip()
        if text:
            (added if line.added else removed).add((line.file, text))
    return added, removed


def matches_resolved(ledger: Ledger, finding: Finding) -> str | None:
    """Name a resolved finding with the same rule and file whose lines overlap this one."""
    for old in ledger.findings:
        if old.status != "resolved" or old.rule != finding.rule or old.file != finding.file:
            continue
        if _overlap(old, finding):
            where = f"{old.rule}, {old.file}"
            return f"{finding.id} repeats {old.id}, which was already resolved ({where})."
    return None


def _overlap(first: Finding, second: Finding) -> bool:
    """Whether two findings point at overlapping lines. Two findings without lines (file-level)
    overlap; one with lines and one without do not.
    """
    if first.line_start is None or second.line_start is None:
        return first.line_start is None and second.line_start is None
    first_end = first.line_end or first.line_start
    second_end = second.line_end or second.line_start
    return first.line_start <= second_end and second.line_start <= first_end


def _commit_id(repo: Path, sha: str) -> str:
    """The full id of the commit sha names, or ValueError; see vidhi.adapters.git.commit_id."""
    return commit_id(repo, sha)


def fix_instructions(context: PrContext[GitHub], comments: list[Comment]) -> tuple[str, ...]:
    """What the owner wrote under the latest /fix that no fix round has used yet."""
    comment = _unused_fix(context, comments)
    if comment is None:
        return ()
    text = comment.body.strip().removeprefix(FIX.word).strip()
    return (f"\nThe owner wrote with {FIX.word}:\n{text}",) if text else ()


# Exempt from the argument limit: each is a separate fact about the step that is about to run.
def step_prompt(  # noqa: PLR0913, PLR0917
    step: str,
    pr: int,
    context: PrContext[GitHub],
    arguments: tuple[str, ...],
    comments: list[Comment],
    head: str = "",
) -> str:
    """The step's skill with its arguments, what the owner wrote with /fix, and how big a review
    or QA check is."""
    said = () if step in UNTOLD_STEPS else fix_instructions(context, comments)
    prompt = " ".join((f"/vidhi:{step} {pr}", *arguments, *said))
    notice = notice_for(context, pr, step, comments, head)
    return prompt + notice + choice_notice(context, step, comments)


def note_fix_used(context: PrContext[GitHub], pr: int, comments: list[Comment]) -> None:
    """Say on the PR that a fix round got what the owner wrote, so no later round gets it again.
    comments are the ones the round started with."""
    comment = _unused_fix(context, comments)
    if comment is None or not fix_instructions(context, comments):
        return
    project = context.project.id
    post_team(
        context.github,
        pr,
        working(
            f"The team got what you wrote with `{FIX.word}`.\n"
            f"<!-- harness-fix-said v1 project={project} comment={comment.id} -->"
        ),
    )


def _unused_fix(context: PrContext[GitHub], comments: list[Comment]) -> Comment | None:
    """The latest approver /fix comment, unless a fix round already got its words."""
    used = {
        str(marker.fields.get("comment"))
        for comment in comments
        if comment.author in context.trusted
        for marker in read_markers(comment.body, kind="fix-said", project=context.project.id)
    }
    asked = [
        comment
        for comment in comments
        if is_command(comment.body, FIX.word) and is_approver_comment(comment, context.approvers)
    ]
    latest = asked[-1] if asked else None
    return latest if latest and str(latest.id) not in used else None


def fix_round_refusal(
    context: PrContext[GitHub], pr: int, comments: list[Comment], round_number: int
) -> str | None:
    """A fix round past the limit waits for an approver's /fix, and the PR is marked stuck."""
    disputes = disputes_of(context, comments)
    gaps = gap_standing(
        comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    ).returned_runs
    asked = revisions_after_tests(
        comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )
    if round_number - 1 - disputes.returned - len(gaps) - len(asked) < MAX_FIX_ROUNDS:
        return None
    if fix_unused(
        comments,
        step="fix",
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
        returned=disputes.returned_runs | gaps,
    ):
        return None
    context.github.add_labels(pr, [STUCK_LABEL])
    return f"Fix round cap reached; waiting for the owner's {FIX.word}."
