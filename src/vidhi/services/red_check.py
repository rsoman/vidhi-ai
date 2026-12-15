"""Mechanical red check (spec 002 AC10), ported from Vaikhari's harness (spec 014 AC10).

After `/tests`, every test file the PR changed is run once, with a JUnit XML report. Each new test
must fail for the right reason before the lead engineer reviews it:
- good red: an assertion failure (a wrong status such as 501 shows up as one) or
  NotImplementedError from a stub;
- bad red: an error outside the test body (import, collection, fixture), any other exception, a
  skip, or a test that already passes.
In a test file the PR only extends, tests that existed at the base commit are not judged (they are
listed by running the file once in a temporary checkout of base). The commands come from the
project's [[runners]] (the owner's settings), never from an agent, and run in the same minimal
environment as a team run, because the tests were written by an agent (spec 001 AC26).
"""

import os
import re
import subprocess
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from vidhi.core.project import Project, Runner

# Exception types that mean "the code is not there yet": the right reason to fail.
GOOD_FAILURES = ("AssertionError", "NotImplementedError")
# pytest reports a bare assert as "assert 1 == 2"; vitest as "expected ... to ...".
ASSERTION_TEXT = re.compile(r"^(assert |expected )", re.IGNORECASE)
# Test file names the check looks at: pytest's test_*.py and vitest's *.test.ts(x).
TEST_FILE = re.compile(r"(^|/)(test_[^/]*\.py|[^/]*\.test\.tsx?)$")


@dataclass(frozen=True)
class RedResult:
    """The red check's verdict: passed only when every new test failed for the right reason;
    otherwise problems lists each bad test as "<file>::<test>: <reason>"."""

    passed: bool
    problems: tuple[str, ...]


def red_check(
    repo: Path, project: Project, *, base: str, env: Mapping[str, str] | None = None
) -> RedResult:
    """Run the PR's changed test files and judge how each new test fails (spec 002 AC10).

    env is the whole environment the test commands get; None builds a team run's minimal
    environment from this process's own (vidhi.services.run_step.minimal_env), so the owner's tokens never
    reach code an agent wrote.

    How:
    1. list the test files added or changed since base (changed_test_files); none is a failure,
       because a /tests step that wrote no test has nothing to review;
    2. for each file, find the runner whose prefix it starts with; a file with no runner, or a
       runner without junit arguments, is a problem (the check cannot read its results);
    3. for a changed file, collect the names of the tests it had at base, which are not judged;
    4. run the file with a JUnit report; no report means it broke before any test ran;
    5. classify every other test in the report and collect the bad reds.
    """
    if env is None:
        with tempfile.TemporaryDirectory(prefix="vidhi-gh-") as gh_config:
            return red_check(repo, project, base=base, env=_team_env(Path(gh_config)))
    files = changed_test_files(repo, base)
    if not files:
        return RedResult(False, ("The PR has no new tests to check (no new tests).",))
    problems: list[str] = []
    for path, status in files:
        runner = next((r for r in project.runners if path.startswith(r.prefix)), None)
        if runner is None or not runner.junit:
            problems.append(f"{path}: no runner with a JUnit report in the project settings")
            continue
        # In a file the PR only extends, tests that already existed at base are not judged.
        existing = _tests_at(repo, runner, path, base, env) if status == "M" else set[str]()
        report = _report(repo, runner, path, env)
        if report is None:
            problems.append(f"{path}: the runner wrote no test report (error before any test ran)")
            continue
        problems += [
            f"{path}::{name}: {reason}" for name, reason in classify(report) if name not in existing
        ]
    return RedResult(not problems, tuple(problems))


def _team_env(gh_config: Path) -> dict[str, str]:
    """A team run's minimal environment, built from this process's own (role engineer).

    Imported here because vidhi.services.run_step imports this module; a top-level import would be circular.
    """
    from vidhi.services.run_step import minimal_env

    return minimal_env(dict(os.environ), role="engineer", gh_config=gh_config)


def changed_test_files(repo: Path, base: str) -> list[tuple[str, str]]:
    """(path, "A" or "M") for test files added or changed since base, sorted; deleted ones left out.

    How: `git diff --name-status --diff-filter=AM base..HEAD` prints "<status>\\t<path>" per
    file; lines are split on the tab and only names TEST_FILE accepts are kept.
    """
    lines = _git(repo, "diff", "--name-status", "--diff-filter=AM", f"{base}..HEAD").splitlines()
    pairs = [(line.split("\t")[1], line.split("\t")[0]) for line in lines if "\t" in line]
    return sorted((path, status) for path, status in pairs if TEST_FILE.search(path))


def _tests_at(repo: Path, runner: Runner, path: str, base: str, env: Mapping[str, str]) -> set[str]:
    """Names of the tests in this file at base, from one run in a temporary checkout of base.

    How: `git worktree add --detach` checks base out into a temporary folder without touching the
    working tree; the file is run there; the worktree is removed even if the run fails. A run
    that writes no report (the file did not run at base) gives no names.
    """
    with tempfile.TemporaryDirectory() as folder:
        checkout = Path(folder) / "base"
        _git(repo, "worktree", "add", "--detach", "-q", str(checkout), base)
        try:
            report = _report(checkout, runner, path, env)
        finally:
            _git(repo, "worktree", "remove", "--force", str(checkout))
    if report is None:
        return set()
    root = ElementTree.fromstring(report)  # noqa: S314 (report written by our own test run)
    return {_test_id(case) for case in root.iter("testcase")}


def _report(checkout: Path, runner: Runner, path: str, env: Mapping[str, str]) -> str | None:
    """Run one test file with a JUnit report and return the report, or None if none was written.

    How: the runner's command runs in its cwd with {path} replaced by the file's path relative to
    that cwd, then the junit arguments with {junit} replaced by a report path in a temporary
    folder. Arguments go as a list (no shell), so paths with spaces are safe. The command's own
    exit code is ignored: failing tests are expected; the report says how they failed.
    """
    cwd = checkout / runner.cwd
    relative = (checkout / path).relative_to(cwd).as_posix()
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "report.xml"
        command = [part.replace("{path}", relative) for part in runner.command]
        command += [part.replace("{junit}", str(report)) for part in runner.junit]
        subprocess.run(  # noqa: S603 (the owner's runner command, no shell)
            command, cwd=cwd, env=dict(env), capture_output=True, text=True, check=False
        )
        return report.read_text(encoding="utf-8") if report.exists() else None


def classify(xml: str) -> list[tuple[str, str]]:
    """(test name, reason) for every test in a JUnit report that is not a good red."""
    root = ElementTree.fromstring(xml)  # noqa: S314 (report written by our own test run)
    bad: list[tuple[str, str]] = []
    for case in root.iter("testcase"):
        reason = _bad_reason(case)
        if reason:
            bad.append((_test_id(case), reason))
    return bad


def _test_id(case: ElementTree.Element) -> str:
    """Class and name, so test_it in two classes (or parametrised cases) stay apart."""
    classname, name = case.get("classname", ""), case.get("name", "?")
    return f"{classname}.{name}" if classname else name


def _git(repo: Path, *args: str) -> str:
    """Run one git command in repo and return its output; a failure raises CalledProcessError."""
    return subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        ["git", "-C", str(repo), *args],  # noqa: S607 (git from PATH, as everywhere in vidhi)
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _bad_reason(case: ElementTree.Element) -> str | None:
    """Why this test is a bad red, or None if it failed for the right reason.

    How, in order: an <error> element is a failure outside the test body (setup, fixture,
    import); a <skipped> element is a skip; no <failure> means the test passed; a failure whose
    type or message names AssertionError or NotImplementedError, or whose message reads like an
    assertion ("assert ...", "expected ..."), is good; any other failure is the wrong reason.
    """
    error = case.find("error")
    if error is not None:
        return f"error outside the test body ({_summary(error)})"
    if case.find("skipped") is not None:
        return "skipped; a new test must run and fail"
    failure = case.find("failure")
    if failure is None:
        return "already passes; a new test must fail before the code exists"
    kind = failure.get("type", "")
    message = failure.get("message", "")
    if any(good in kind or message.startswith(good) for good in GOOD_FAILURES):
        return None
    if ASSERTION_TEXT.match(message):
        return None
    return f"fails for the wrong reason ({_summary(failure)})"


def _summary(element: ElementTree.Element) -> str:
    """The failure's message, or else the last line of its traceback, cut to 200 characters."""
    lines = (element.text or "").strip().splitlines()
    text = element.get("message") or (lines[-1] if lines else "")
    return text.splitlines()[0][:200] if text else ""
