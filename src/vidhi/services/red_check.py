"""After the tests step, runs each new test to check it fails for the right reason: a failed
assertion or a missing piece of code, not a broken setup.
"""

import re
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from vidhi.adapters.claude_cli import minimal_env
from vidhi.adapters.git import run_git
from vidhi.adapters.processes import run_command
from vidhi.config.env import environment
from vidhi.core.claude_sign_in import NOTHING_GIVEN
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
    # Each new test that failed, with what the runner printed about it.
    failures: tuple[tuple[str, str], ...] = ()


def red_check(
    repo: Path, project: Project, *, base: str, env: Mapping[str, str] | None = None
) -> RedResult:
    """Run the PR's changed test files and judge each new test. They run without the owner's tokens,
    because an agent wrote them.
    """
    if env is None:
        with tempfile.TemporaryDirectory(prefix="vidhi-gh-") as gh_config:
            return red_check(repo, project, base=base, env=_team_env(Path(gh_config)))
    files = changed_test_files(repo, base)
    if not files:
        return RedResult(False, ("The PR has no new tests to check (no new tests).",))
    problems: list[str] = []
    failures: list[tuple[str, str]] = []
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
        failures += [
            (f"{path}::{name}", text) for name, text in failing(report) if name not in existing
        ]
    return RedResult(not problems, tuple(problems), tuple(failures))


def _team_env(gh_config: Path) -> dict[str, str]:
    """A team run's minimal environment, built from this process's own (role engineer)."""
    return minimal_env(
        dict(environment()), role="engineer", gh_config=gh_config, sign_in=NOTHING_GIVEN
    )


def changed_test_files(repo: Path, base: str) -> list[tuple[str, str]]:
    """The test files added or changed since base."""
    out = run_git(repo, "diff", "--name-status", "--diff-filter=AM", "-z", f"{base}..HEAD")
    fields = out.split("\0")[:-1]  # the output ends with a NUL, which leaves one empty field
    pairs = [(path, status) for status, path in zip(fields[::2], fields[1::2], strict=True)]
    return sorted((path, status) for path, status in pairs if TEST_FILE.search(path))


def _tests_at(repo: Path, runner: Runner, path: str, base: str, env: Mapping[str, str]) -> set[str]:
    """The tests the file already had at base, found by running it in a temporary copy."""
    with tempfile.TemporaryDirectory() as folder:
        checkout = Path(folder) / "base"
        run_git(repo, "worktree", "add", "--detach", "-q", str(checkout), base)
        try:
            report = _report(checkout, runner, path, env)
        finally:
            run_git(repo, "worktree", "remove", "--force", str(checkout))
    if report is None:
        return set()
    root = ElementTree.fromstring(report)  # noqa: S314 (report written by our own test run)
    return {_test_id(case) for case in root.iter("testcase")}


def _report(checkout: Path, runner: Runner, path: str, env: Mapping[str, str]) -> str | None:
    """Run one test file and return its report, or None. A failing test is expected here."""
    cwd = checkout / runner.cwd
    relative = (checkout / path).relative_to(cwd).as_posix()
    with tempfile.TemporaryDirectory() as folder:
        report = Path(folder) / "report.xml"
        command = [part.replace("{path}", relative) for part in runner.command]
        command += [part.replace("{junit}", str(report)) for part in runner.junit]
        run_command(command, cwd=cwd, env=env)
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


def failing(xml: str) -> list[tuple[str, str]]:
    """(test name, output) for every test in a JUnit report that did not pass."""
    root = ElementTree.fromstring(xml)  # noqa: S314 (report written by our own test run)
    found: list[tuple[str, str]] = []
    for case in root.iter("testcase"):
        # An element with no children counts as false, so compare with None.
        problem = case.find("failure") if case.find("failure") is not None else case.find("error")
        if problem is not None:
            found.append((_test_id(case), problem.text or problem.get("message", "")))
    return found


def _test_id(case: ElementTree.Element) -> str:
    """Class and name, so test_it in two classes (or parametrised cases) stay apart."""
    classname, name = case.get("classname", ""), case.get("name", "?")
    return f"{classname}.{name}" if classname else name


def _bad_reason(case: ElementTree.Element) -> str | None:
    """Why a test failed for the wrong reason, or None."""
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
