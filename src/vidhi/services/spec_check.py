"""Finds the specs to check and runs the spec check. It changes nothing."""

import subprocess
from pathlib import Path

from vidhi.adapters.git import commit_id, run_git
from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.proof_table import has_table, proof_problems
from vidhi.core.spec_check import (
    Problem,
    SpecCheckResult,
    find_problems,
    find_warnings,
    new_problems,
    report,
)

# Where a clone keeps the default branch as GitHub has it.
DEFAULT_BRANCH = "origin/HEAD"
# How to fix the spec and run the check again, shown under any problem list.
AGAIN = "Fix each line above, then run `harness-spec-check --spec <file>` again."


def check_spec_file(repo: Path, spec: str) -> SpecCheckResult:
    """Check one spec in the working tree in full (the product owner's run before the PR)."""
    text = _read(repo / spec)
    try:
        before = base_text(repo, DEFAULT_BRANCH, spec)
    except ValueError:
        # This checkout does not know the default branch, so the spec is taken as new.
        before = None
    return _result(
        report(spec, _in_order([*find_problems(text), *_table_problems(text, before)])),
        checked=[spec],
        warnings=report(spec, find_warnings(text)),
    )


def check_pr_specs(repo: Path, base: str) -> SpecCheckResult:
    """Check each spec the PR adds or changes. An older spec is only checked for new problems."""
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
        lines.extend(report(spec, _in_order([*problems, *_table_problems(text, before)])))
        warnings.extend(report(spec, found))
    if not specs:
        return SpecCheckResult(True, "No spec changed in this PR, so there is nothing to check.")
    return _result(lines, checked=specs, warnings=warnings)


def _table_problems(text: str, before: str | None) -> list[Problem]:
    """What is wrong with the spec's proof table. before is the spec on the default branch, or
    None for a new one; an older spec that never had a table needs none."""
    if before is None:
        return proof_problems(text)
    if not has_table(before):
        return []
    return new_problems(proof_problems(before), proof_problems(text))


def _in_order(problems: list[Problem]) -> list[Problem]:
    """The problems in line order."""
    return sorted(problems, key=lambda problem: problem.line)


def changed_specs(repo: Path, base: str) -> list[str]:
    """The spec files the PR adds or changes."""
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
