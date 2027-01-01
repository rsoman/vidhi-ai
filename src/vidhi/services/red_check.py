"""After the tests step, runs each new test to check it fails for the right reason: a failed
check or a missing piece of code, not a broken setup.
"""

import tempfile
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git import add_worktree, run_git
from vidhi.core.new_tests_report import NotJudged
from vidhi.core.project import Project, Runner
from vidhi.core.replan import Redo
from vidhi.core.test_files import is_test_name, kind_for, looked_for
from vidhi.core.test_runs import FileRun
from vidhi.core.test_verdict import NO_REPORT, RAN_NONE, Case, read_cases, unexpected
from vidhi.services.test_runner import CheckRun
from vidhi.services.test_settings import SettingsForTestsError, settings_for_tests

NO_FOLDER = "{path} is in no test folder of the project settings."
NO_NEW_TESTS = "No new tests were found. Looked for {names} in {folders}."


@dataclass(frozen=True)
class RedResult:
    """The red check's verdict: passed only when every new test failed for the right reason;
    otherwise problems lists each bad test as "<file>::<test>: <reason>". not_judged names the
    lines of problems that say something could not be judged, not that a test is bad."""

    passed: bool
    problems: tuple[str, ...]
    # Each new test that failed, with what the runner printed about it.
    failures: tuple[tuple[str, str], ...] = ()
    not_judged: tuple[NotJudged, ...] = ()


@dataclass(frozen=True)
class _Trouble:
    """Why a file gave no tests to judge, and whether that is the test's own fault."""

    text: str
    judged: bool = False
    one_file: bool = False


def red_check(repo: Path, project: Project, *, base: str, redo: Redo | None = None) -> RedResult:
    """Run the PR's changed test files and judge each new test. They run with no keys, because an
    agent wrote them.
    """
    try:
        project = settings_for_tests(project)
    except SettingsForTestsError as error:
        return RedResult(False, (str(error),), not_judged=(NotJudged(str(error)),))
    left = _not_redone(repo, redo) if redo else []
    if left:
        return RedResult(False, tuple(left))
    files = _redone(repo, redo) if redo else changed_test_files(repo, base, project.runners)
    if not files:
        # A redo that only removes tests has nothing that could fail.
        return RedResult(True, ()) if redo else RedResult(False, (_nothing_found(project),))
    with CheckRun(image=project.test_image) as check:
        return _judge(check, repo, project, base, files, redo=redo is not None)


def _nothing_found(project: Project) -> str:
    """Say what a new test would have had to be called, and where."""
    folders = dict.fromkeys(runner.prefix for runner in project.runners)
    return NO_NEW_TESTS.format(
        names=", ".join(looked_for(project.runners)),
        folders=", ".join(folders) or "a test folder of the project settings",
    )


def _not_redone(repo: Path, redo: Redo) -> list[str]:
    """The test files listed to be added or changed that are missing or as they were."""
    left: list[str] = []
    for path, action in sorted(redo.files.items()):
        if action == "remove":
            continue
        if not (repo / path).is_file():
            left.append(f"{path}: listed to {action}, but it is not there")
        elif not run_git(repo, "diff", "--name-only", redo.freeze, "HEAD", "--", path).strip():
            left.append(f"{path}: listed to {action}, but it did not change")
    return left


def _redone(repo: Path, redo: Redo) -> list[tuple[str, str]]:
    """The listed test files that have to fail again, as added or changed files."""
    return sorted(
        (path, "A" if action == "add" else "M")
        for path, action in redo.files.items()
        if action != "remove" and (repo / path).is_file()
    )


def _judge(  # noqa: PLR0913
    check: CheckRun,
    repo: Path,
    project: Project,
    base: str,
    files: list[tuple[str, str]],
    *,
    redo: bool,
) -> RedResult:
    """Run each changed test file and collect what is wrong with its new tests."""
    problems: list[str] = []
    failures: list[tuple[str, str]] = []
    not_judged: list[NotJudged] = []
    judged = 0
    for path, status in files:
        runner = kind_for(path, project.runners)
        if runner is None and project.runners:
            problems.append(NO_FOLDER.format(path=path))
            continue
        if runner is None or not runner.writes_report:
            problems.append(f"{path}: no runner with a JUnit report in the project settings")
            not_judged.append(NotJudged(problems[-1]))
            continue
        # In a redo the code exists, so a changed file is judged as a whole.
        changed = redo and status == "M"
        since = base if status == "M" and not redo else ""
        found, trouble = _new_cases(check, repo, runner, path, since)
        if trouble:
            problems.append(trouble.text)
            if not trouble.judged:
                not_judged.append(NotJudged(trouble.text, trouble.one_file))
            continue
        judged += len(found)
        bad, failed = _verdicts(path, runner, found, changed)
        problems += bad
        failures += failed
    if not problems and not judged:
        problems.append(_nothing_found(project))
    return RedResult(not problems, tuple(problems), tuple(failures), tuple(not_judged))


def _verdicts(
    path: str, runner: Runner, found: list[Case], changed: bool
) -> tuple[list[str], list[tuple[str, str]]]:
    """What is wrong with a file's new tests, and how each failed. In a changed file of a redo,
    a test that passes may be an unchanged one, so only one of them has to fail."""
    problems: list[str] = []
    failures: list[tuple[str, str]] = []
    if changed and all(case.outcome == "passed" for case in found):
        problems.append(f"{path}: no test in this file fails, so it shows no change")
    for case in found:
        shown = _shown(path, case.name)
        reason = None if changed and case.outcome == "passed" else unexpected(case, runner)
        if reason:
            problems.append(f"{path}::{shown}: {reason}")
        if case.outcome in ("failed", "error"):
            failures.append((f"{path}::{shown}", case.text or case.message))
    return problems, failures


def _shown(path: str, name: str) -> str:
    """The test's name, without the file again where the tool writes it in front."""
    return name.removeprefix(path.rsplit(".", 1)[0].replace("/", ".") + ".")


def _new_cases(
    check: CheckRun, repo: Path, runner: Runner, path: str, base: str
) -> tuple[list[Case], _Trouble | None]:
    """The tests the PR adds to a file, or why there are none to judge. base is given for a file the
    PR only extends, whose old tests are left out."""
    existing = set[str]()
    if base:
        existing, before = _tests_at(check, repo, runner, path, base)
        if before.problem:
            return [], _Trouble(f"{path}: {before.problem}", one_file=before.one_file)
    run = check.run(repo, runner, path)
    if run.problem:
        return [], _Trouble(f"{path}: {run.problem}", one_file=run.one_file)
    cases = None if run.report is None else read_cases(run.report)
    if cases is None:
        return [], _Trouble(NO_REPORT.format(path=path, label=runner.name or runner.prefix))
    if not cases:
        return [], _Trouble(f"{path}: {RAN_NONE}", judged=True)
    return [case for case in cases if case.name not in existing], None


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
) -> tuple[set[str], FileRun]:
    """The tests the file already had at base, found by running it in a temporary copy, and how
    that run ended."""
    with tempfile.TemporaryDirectory() as folder:
        checkout = Path(folder) / "base"
        add_worktree(repo, checkout, base)
        try:
            run = check.run(checkout, runner, path)
        finally:
            run_git(repo, "worktree", "remove", "--force", str(checkout))
    cases = None if run.report is None else read_cases(run.report)
    return {case.name for case in cases or []}, run
