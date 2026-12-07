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
    2. turn the agent's fix_sha into a full commit id first, so a value such as "--output=x" is
       refused instead of reaching git as an option;
    3. read the test as it is in the fix commit, check it is a regular file there (a symlink would
       let the "after" run use some other, passing file), and check the fix has a parent commit;
    4. check out the parent in a temporary git worktree, add the new test there, and run it: it must
       fail. Nothing is created or written if any folder on the way is a symlink in the old commit,
       so such a link cannot redirect the write elsewhere on disk;
    5. check out the fix commit in another worktree, make the same symlink check, and run the
       test: it must pass.

    Worktrees are separate folders, so the person's own checkout is never touched, and both are
    removed even when a run fails.
    """
    parts = Path(test_path).parts
    if Path(test_path).is_absolute() or ".." in parts:
        return CheckResult(False, f"Test path must stay inside the repository: {test_path}")
    runner = next((r for r in project.runners if _under(test_path, r.prefix)), None)
    if runner is None:
        return CheckResult(False, f"No test runner in the project settings for {test_path}")
    try:
        fix_sha = _commit_id(repo, fix_sha)
    except ValueError as error:
        return CheckResult(False, str(error))
    try:
        test_source = _git(repo, "show", f"{fix_sha}:{test_path}")
        _git(repo, "rev-parse", "--verify", "-q", f"{fix_sha}^")
    except subprocess.CalledProcessError:
        return CheckResult(
            False, f"{test_path} is not in the fix commit {fix_sha}, or that commit has no parent"
        )
    # ls-tree prints "<mode> <type> <id>\t<path>"; 100644 and 100755 are regular files, 120000 is
    # a symlink.
    mode = _git(repo, "ls-tree", fix_sha, "--", test_path).split(" ", 1)[0]
    if mode not in ("100644", "100755"):
        return CheckResult(False, f"{test_path} must be a regular file in the fix commit")
    with tempfile.TemporaryDirectory() as folder:
        before = Path(folder) / "before"
        _git(repo, "worktree", "add", "--detach", "-q", str(before), f"{fix_sha}^")
        try:
            target = before / test_path
            # Checked before mkdir: even creating a folder through a symlink would write outside
            # the worktree (review B1).
            if not _no_symlink_on_the_way(before, test_path):
                return CheckResult(
                    False, f"{test_path} leads outside the repository in the commit before the fix"
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(test_source, encoding="utf-8")
            if not _runs_in(runner, test_path):
                return CheckResult(
                    False,
                    f"Runner folder {runner.cwd} does not hold {test_path}; check [[runners]] "
                    "in the project settings",
                )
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
            if not _no_symlink_on_the_way(after, test_path):
                return CheckResult(
                    False, f"{test_path} leads outside the repository in the fix commit"
                )
            if not _run(runner, after, test_path):
                return CheckResult(False, f"{test_path} still fails after the fix")
        finally:
            _git(repo, "worktree", "remove", "--force", str(after))
    return CheckResult(True, f"{test_path} failed before the fix and passes after it")


def _under(test_path: str, prefix: str) -> bool:
    """Whether test_path is inside the folder prefix, compared by whole folder names.

    Why not str.startswith: prefix "pkg/" written as "pkg" would then also match "pkg_other/t.py".
    """
    prefix_parts = Path(prefix).parts
    return Path(test_path).parts[: len(prefix_parts)] == prefix_parts


def _no_symlink_on_the_way(checkout: Path, test_path: str) -> bool:
    """Whether no folder or file on test_path inside checkout is a symlink.

    Why: the checkouts come from commits an agent wrote, and a symlink there could point the test
    write, or the test run, at any place on disk.

    How: walk the path one part at a time from the checkout folder; parts that do not exist yet
    are fine (they will be created as real folders), an existing symlink is not.
    """
    current = checkout
    for part in Path(test_path).parts:
        current = current / part
        if current.is_symlink():
            return False
    return True


def _runs_in(runner: Runner, test_path: str) -> bool:
    """Whether the test file sits inside the runner's working folder, so _run can name it relative
    to that folder. A settings mistake then gives a clear result instead of a ValueError.
    """
    return _under(test_path, runner.cwd)


def _run(runner: Runner, checkout: Path, test_path: str) -> bool:
    """True if the test passes. The command comes from the owner's settings, never an agent."""
    cwd = checkout / runner.cwd
    relative = (checkout / test_path).relative_to(cwd).as_posix()
    command = [part.replace("{path}", relative) for part in runner.command]
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)  # noqa: S603
    return result.returncode == 0


def find_reverts(repo: Path, fix_shas: list[str]) -> str | None:
    """Name the lines the latest fix removed that an earlier fix in the PR had added (C70, AC21).

    Why: when fix 3 undoes fix 1, the review loop is going round in circles; it stops and asks the
    owner instead of spending more turns.

    How: collect the (file, line) pairs every earlier fix added, take the pairs the latest fix
    removed, and report the overlap. Each commit is resolved first, so a value such as
    "--output=x" raises ValueError instead of reaching git as an option.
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
    """(added, removed) as (file, stripped line) pairs for one commit, ignoring blank lines.

    Why stripped: a fix that only re-indents a line still counts as the same line.

    How: ask git for the commit's diff with no context lines, in a fixed format whatever the
    person's git settings (a/ and b/ name prefixes, no colour, no external diff tools). Then read
    it line by line: the "---"/"+++" header lines name the file, "@@" starts a hunk, and inside a
    hunk "+" lines were added and "-" lines removed.
    """
    diff = _git(
        repo,
        "diff",
        "--unified=0",
        "--no-renames",
        "--src-prefix=a/",
        "--dst-prefix=b/",
        "--no-ext-diff",
        "--no-textconv",
        "--no-color",
        f"{sha}^",
        sha,
    )
    added: set[tuple[str, str]] = set()
    removed: set[tuple[str, str]] = set()
    current = ""
    in_header = False
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            # Header lines follow until the first hunk. The file name is not read from this line,
            # because a path such as "a b/c.py" makes "a/... b/..." ambiguous (review N1).
            in_header = True
        elif in_header and line.startswith(("--- a/", "+++ b/")):
            # The old name (for a deleted file) then the new name; git may end it with a tab.
            current = line[6:].rstrip("\t")
        elif in_header and line.startswith(('--- "a/', '+++ "b/')):
            # A name with special characters comes quoted ("a/x\ty"): keep git's escaped form.
            current = line[7:].rstrip("\t").removesuffix('"')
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


def _commit_id(repo: Path, sha: str) -> str:
    """The full id of the commit sha names, or ValueError if it names none.

    Why: shas come from agents. --end-of-options makes git read the value as a revision, never as
    an option such as --output, and ^{commit} refuses anything that is not a commit.
    """
    try:
        return _git(
            repo, "rev-parse", "--verify", "-q", "--end-of-options", f"{sha}^{{commit}}"
        ).strip()
    except subprocess.CalledProcessError as error:
        raise ValueError(f"{sha} is not a commit in this repository") from error


def _git(repo: Path, *args: str) -> str:
    """Run git in repo with fixed arguments and return its output; a git failure raises."""
    result = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        ["git", "-C", str(repo), *args],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout
