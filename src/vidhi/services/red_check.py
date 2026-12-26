"""After the tests step, runs each new test to check it fails for the right reason: a failed
check or a missing piece of code, not a broken setup.
"""

import tempfile
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git import add_worktree, run_git
from vidhi.core.project import Project, Runner
from vidhi.core.test_files import is_test_name, kind_for, looked_for
from vidhi.core.test_verdict import NO_REPORT, RAN_NONE, Case, read_cases, unexpected
from vidhi.services.test_runner import CheckRun
from vidhi.services.test_settings import SettingsForTestsError, settings_for_tests

NO_FOLDER = "{path} is in no test folder of the project settings."
NO_NEW_TESTS = "No new tests were found. Looked for {names} in {folders}."


@dataclass(frozen=True)
class RedResult:
    """The red check's verdict: passed only when every new test failed for the right reason;
    otherwise problems lists each bad test as "<file>::<test>: <reason>"."""

    passed: bool
    problems: tuple[str, ...]
    # Each new test that failed, with what the runner printed about it.
    failures: tuple[tuple[str, str], ...] = ()


def red_check(repo: Path, project: Project, *, base: str) -> RedResult:
    """Run the PR's changed test files and judge each new test. They run with no keys, because an
    agent wrote them.
    """
    try:
        project = settings_for_tests(project)
    except SettingsForTestsError as error:
        return RedResult(False, (str(error),))
    files = changed_test_files(repo, base, project.runners)
    if not files:
        return RedResult(False, (_nothing_found(project),))
    with CheckRun(image=project.test_image) as check:
        return _judge(check, repo, project, base, files)


def _nothing_found(project: Project) -> str:
    """Say what a new test would have had to be called, and where."""
    folders = dict.fromkeys(runner.prefix for runner in project.runners)
    return NO_NEW_TESTS.format(
        names=", ".join(looked_for(project.runners)),
        folders=", ".join(folders) or "a test folder of the project settings",
    )


def _judge(
    check: CheckRun, repo: Path, project: Project, base: str, files: list[tuple[str, str]]
) -> RedResult:
    """Run each changed test file and collect what is wrong with its new tests."""
    problems: list[str] = []
    failures: list[tuple[str, str]] = []
    judged = 0
    for path, status in files:
        runner = kind_for(path, project.runners)
        if runner is None and project.runners:
            problems.append(NO_FOLDER.format(path=path))
            continue
        if runner is None or not runner.writes_report:
            problems.append(f"{path}: no runner with a JUnit report in the project settings")
            continue
        found, problem = _new_cases(check, repo, runner, path, base if status == "M" else "")
        if problem:
            problems.append(problem)
            continue
        judged += len(found)
        for case in found:
            shown = _shown(path, case.name)
            reason = unexpected(case, runner)
            if reason:
                problems.append(f"{path}::{shown}: {reason}")
            if case.outcome in ("failed", "error"):
                failures.append((f"{path}::{shown}", case.text or case.message))
    if not problems and not judged:
        problems.append(_nothing_found(project))
    return RedResult(not problems, tuple(problems), tuple(failures))


def _shown(path: str, name: str) -> str:
    """The test's name, without the file again where the tool writes it in front."""
    return name.removeprefix(path.rsplit(".", 1)[0].replace("/", ".") + ".")


def _new_cases(
    check: CheckRun, repo: Path, runner: Runner, path: str, base: str
) -> tuple[list[Case], str]:
    """The tests the PR adds to a file, or why they cannot be judged. base is given for a file the
    PR only extends, whose old tests are left out."""
    existing = set[str]()
    if base:
        existing, problem = _tests_at(check, repo, runner, path, base)
        if problem:
            return [], f"{path}: {problem}"
    run = check.run(repo, runner, path)
    if run.problem:
        return [], f"{path}: {run.problem}"
    cases = None if run.report is None else read_cases(run.report)
    if cases is None:
        return [], NO_REPORT.format(path=path, label=runner.name or runner.prefix)
    if not cases:
        return [], f"{path}: {RAN_NONE}"
    return [case for case in cases if case.name not in existing], ""


def changed_test_files(
    repo: Path, base: str, runners: tuple[Runner, ...] = ()
) -> list[tuple[str, str]]:
    """The files added or changed since base that have a test's name."""
    out = run_git(repo, "diff", "--name-status", "--diff-filter=AM", "-z", f"{base}..HEAD")
    fields = out.split("\0")[:-1]  # the output ends with a NUL, which leaves one empty field
    pairs = [(path, status) for status, path in zip(fields[::2], fields[1::2], strict=True)]
    return sorted((path, status) for path, status in pairs if is_test_name(path, runners))


def _tests_at(
    check: CheckRun, repo: Path, runner: Runner, path: str, base: str
) -> tuple[set[str], str]:
    """The tests the file already had at base, found by running it in a temporary copy, and what
    stopped that run, if anything did."""
    with tempfile.TemporaryDirectory() as folder:
        checkout = Path(folder) / "base"
        add_worktree(repo, checkout, base)
        try:
            run = check.run(checkout, runner, path)
        finally:
            run_git(repo, "worktree", "remove", "--force", str(checkout))
    cases = None if run.report is None else read_cases(run.report)
    return {case.name for case in cases or []}, run.problem
