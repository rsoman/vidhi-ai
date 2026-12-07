"""CI test guard (plan "Guardrails", spec 002 AC12).

After the freeze point (the commit the test review passed), a frozen test file may not be changed
or deleted unless the owner allowed it. New test files are fine, and so are new lines appended at
the end of a frozen file (new tests), as long as the frozen content above them is untouched.
An AI PR with implementation commits but no freeze point fails: its tests were never reviewed.
"""

import argparse
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from vidhi.paths import matches
from vidhi.project import Project, ProjectConfigError, load_project


@dataclass(frozen=True)
class GuardResult:
    """Whether the test guard passed, and the message CI prints either way."""

    passed: bool
    message: str


def check_tests(
    repo: Path, project: Project, *, freeze: str | None, head: str, allowed: bool
) -> GuardResult:
    """Fail if a test file frozen at the freeze point was changed or deleted (spec 002 AC12).

    Why: once the lead engineer has reviewed the tests against the ACs, an engineer agent must not
    make code pass by bending the tests. How: no freeze point with implementation present fails (the
    tests were never reviewed); the owner's /allow-test-change passes; otherwise each test file
    changed since the freeze must be new, or have new lines only at its end.
    """
    if freeze is None:
        return GuardResult(False, "Implementation commits but no freeze point: tests not reviewed.")
    if allowed:
        return GuardResult(True, "The owner allowed test changes (/allow-test-change).")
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


def _git(repo: Path, *args: str) -> str:
    """Run git in repo with fixed arguments and return its output.

    A list of arguments and no shell, so no file name can inject a command; check=True turns a git
    failure into an exception instead of an empty answer that would look like "nothing changed".
    """
    result = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        ["git", "-C", str(repo), *args],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def _changes(repo: Path, freeze: str, head: str) -> list[tuple[str, str]]:
    """(status, path) per file changed since the freeze point. Renames count as delete + add."""
    out = _git(repo, "diff", "--name-status", "--no-renames", f"{freeze}..{head}")
    changes: list[tuple[str, str]] = []
    for line in out.splitlines():
        status, _, path = line.partition("\t")
        changes.append((status[:1], path))
    return changes


def _only_appended(repo: Path, freeze: str, head: str, path: str) -> bool:
    """True if the frozen content is an exact prefix of the new file: only new lines at the end.

    Lines inserted anywhere else, even without deleting any (a skip marker, an early return),
    change a frozen test and fail the guard.
    """
    before = _git(repo, "show", f"{freeze}:{path}")
    after = _git(repo, "show", f"{head}:{path}")
    # A frozen file without a final newline would let text be added to its last line.
    whole_lines = before == "" or before.endswith("\n")
    return whole_lines and len(after) > len(before) and after.startswith(before)


def main() -> None:
    """Console entry point `harness-test-guard` for CI.

    Exit codes: 0 passed, 1 frozen tests changed, 2 the project's settings are missing or invalid.
    """
    parser = argparse.ArgumentParser(description="Fail if frozen tests changed (spec 002 AC12).")
    parser.add_argument("--freeze", help="commit SHA of the freeze point; omit if none recorded")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument(
        "--allow", action="store_true", help="the owner commented /allow-test-change"
    )
    args = parser.parse_args()
    root = Path.cwd()
    try:
        project = load_project(root)
    except ProjectConfigError as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    result = check_tests(root, project, freeze=args.freeze, head=args.head, allowed=args.allow)
    print(result.message)
    sys.exit(0 if result.passed else 1)
