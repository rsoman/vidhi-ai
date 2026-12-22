"""Finds the specs to check (one file, or the ones a PR adds or changes) and runs the spec check.

Reads git and the working tree only; it changes nothing. The rules (what a problem is) are in
vidhi.core.spec_check.
"""

import subprocess
from pathlib import Path

from vidhi.adapters.git import commit_id, run_git
from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.spec_check import (
    SpecCheckResult,
    find_problems,
    find_warnings,
    new_problems,
    report,
)

# How to fix the spec and run the check again, shown under any problem list.
AGAIN = "Fix each line above, then run `harness-spec-check --spec <file>` again."


def check_spec_file(repo: Path, spec: str) -> SpecCheckResult:
    """Check one spec in the working tree in full (the product owner's run before the PR)."""
    text = _read(repo / spec)
    return _result(
        report(spec, find_problems(text)),
        checked=[spec],
        warnings=report(spec, find_warnings(text)),
    )


def check_pr_specs(repo: Path, base: str) -> SpecCheckResult:
    """Check every spec the PR adds or changes since base, the way CI runs it.

    How:
    1. list the spec files `git diff base...HEAD` shows as added or modified (the template and
       deleted files are not specs to check);
    2. a spec the PR adds is checked in full;
    3. a spec that exists at base is checked against its base version, and only problems it did
       not already have there count, so a PR that marks an older spec built does not fail for
       what the spec always had.
    """
    lines: list[str] = []
    warnings: list[str] = []
    specs = changed_specs(repo, base)
    for spec in specs:
        text = _read(repo / spec)
        problems, found = find_problems(text), find_warnings(text)
        before = base_text(repo, base, spec)
        if before is not None:
            problems = new_problems(find_problems(before), problems)
            found = new_problems(find_warnings(before), found)
        lines.extend(report(spec, problems))
        warnings.extend(report(spec, found))
    if not specs:
        return SpecCheckResult(True, "No spec changed in this PR, so there is nothing to check.")
    return _result(lines, checked=specs, warnings=warnings)


def changed_specs(repo: Path, base: str) -> list[str]:
    """The spec files the PR adds or modifies, from where it left base, in name order.

    The base is resolved to a commit first, so a value that looks like an option is refused.
    """
    span = f"{commit_id(repo, base)}...HEAD"
    names = run_git(repo, "diff", "--name-only", "--diff-filter=AM", "--no-renames", "-z", span)
    return sorted(name for name in names.split("\0") if SPEC_FILE.match(name))


def base_text(repo: Path, base: str, spec: str) -> str | None:
    """The spec's text at base, or None when the base has no such file (the PR adds it)."""
    revision = f"{commit_id(repo, base)}:{spec}"
    try:
        run_git(repo, "cat-file", "-e", revision)
    except subprocess.CalledProcessError:
        return None
    return run_git(repo, "show", revision)


def _read(path: Path) -> str:
    """A spec file's text; a byte that is not UTF-8 becomes a placeholder, not a crash."""
    return path.read_bytes().decode("utf-8", errors="replace")


def _result(lines: list[str], *, checked: list[str], warnings: list[str]) -> SpecCheckResult:
    """Passed with the files checked when there are no lines, else failed with every line. Any
    warnings are printed after either, and never change the verdict."""
    extra = ["", "Warnings (these do not fail the check):", *warnings] if warnings else []
    if not lines:
        message = "Spec check passed: " + ", ".join(checked) + "."
        return SpecCheckResult(True, "\n".join([message, *extra]))
    count = f"{len(lines)} problem" + ("" if len(lines) == 1 else "s")
    found = [f"Spec check found {count}:", *lines, "", AGAIN]
    return SpecCheckResult(False, "\n".join([*found, *extra]))
