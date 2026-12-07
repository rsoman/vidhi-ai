"""Loop stops (plan "Keeping the loop deterministic", spec 002 AC20, AC21).

- check_regression: a bug fix counts only if its new test fails on the commit before the fix
  and passes on the fix (C69).
- find_reverts: a later fix that removes lines an earlier fix added means the loop is going
  round in circles (C70).
- matches_resolved: a new finding on the same rule, file and lines as a resolved one is the same
  problem coming back (C71).
"""

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from vidhi.ledger import Finding, Ledger
from vidhi.project import Project, Runner


@dataclass(frozen=True)
class CheckResult:
    """Whether a loop-stop check passed, and the message posted either way."""

    passed: bool
    message: str


def check_regression(repo: Path, project: Project, *, fix_sha: str, test_path: str) -> CheckResult:
    """Prove a bug fix with its test: it must fail before the fix and pass after it (C69, AC20).

    Why: a test written after the fix can pass whether or not it tests the bug; only a test that
    fails on the old code proves it reproduces the problem.

    How:
    1. refuse a test path outside the repository, and find the project's runner for its folder;
    2. read the test as it is in the fix commit, and check the fix has a parent commit;
    3. check out the parent in a temporary git worktree, add the new test there, and run it: it must
       fail;
    4. check out the fix commit in another worktree and run the test: it must pass.

    Worktrees are separate folders, so the person's own checkout is never touched, and both are
    removed even when a run fails.
    """
    parts = Path(test_path).parts
    if Path(test_path).is_absolute() or ".." in parts:
        return CheckResult(False, f"Test path must stay inside the repository: {test_path}")
    runner = next((r for r in project.runners if test_path.startswith(r.prefix)), None)
    if runner is None:
        return CheckResult(False, f"No test runner in the project settings for {test_path}")
    try:
        test_source = _git(repo, "show", f"{fix_sha}:{test_path}")
        _git(repo, "rev-parse", "--verify", "-q", f"{fix_sha}^")
    except subprocess.CalledProcessError:
        return CheckResult(
            False, f"{test_path} is not in the fix commit {fix_sha}, or that commit has no parent"
        )
    with tempfile.TemporaryDirectory() as folder:
        before = Path(folder) / "before"
        _git(repo, "worktree", "add", "--detach", "-q", str(before), f"{fix_sha}^")
        try:
            target = before / test_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(test_source, encoding="utf-8")
            if _run(runner, before, test_path):
                return CheckResult(
                    False, f"{test_path} passed before the fix, so it proves nothing"
                )
        finally:
            _git(repo, "worktree", "remove", "--force", str(before))
            shutil.rmtree(before, ignore_errors=True)
        after = Path(folder) / "after"
        _git(repo, "worktree", "add", "--detach", "-q", str(after), fix_sha)
        try:
            if not _run(runner, after, test_path):
                return CheckResult(False, f"{test_path} still fails after the fix")
        finally:
            _git(repo, "worktree", "remove", "--force", str(after))
    return CheckResult(True, f"{test_path} failed before the fix and passes after it")


def _run(runner: Runner, checkout: Path, test_path: str) -> bool:
    """True if the test passes. The command comes from the owner's settings, never an agent."""
    cwd = checkout / runner.cwd
    relative = (checkout / test_path).relative_to(cwd).as_posix()
    command = [part.replace("{path}", relative) for part in runner.command]
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)  # noqa: S603
    return result.returncode == 0


def find_reverts(repo: Path, fix_shas: list[str]) -> str | None:
    """Name the lines the latest fix removed that an earlier fix in the PR had added."""
    if len(fix_shas) < 2:
        return None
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
    """(added, removed) as (file, stripped line) pairs for one commit, ignoring blank lines."""
    diff = _git(repo, "diff", "--unified=0", "--no-renames", f"{sha}^", sha)
    added: set[tuple[str, str]] = set()
    removed: set[tuple[str, str]] = set()
    current = ""
    in_header = False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            # "diff --git a/<path> b/<path>": the file name, then header lines until the first hunk.
            current = line.split(" b/", 1)[-1]
            in_header = True
        elif line.startswith("@@"):
            in_header = False
        elif in_header:
            continue
        elif line.startswith("+") and line[1:].strip():
            added.add((current, line[1:].strip()))
        elif line.startswith("-") and line[1:].strip():
            removed.add((current, line[1:].strip()))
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


def _git(repo: Path, *args: str) -> str:
    """Run git in repo with fixed arguments and return its output; a git failure raises."""
    result = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        ["git", "-C", str(repo), *args],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout
