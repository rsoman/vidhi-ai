"""What a bug fix's test must show: an expected failure before the fix, and a pass after it."""

from dataclasses import dataclass

from vidhi.core.runners import Runner
from vidhi.core.test_runs import FileRun
from vidhi.core.test_verdict import NO_REPORT, RAN_NONE, Case, read_cases, unexpected


@dataclass(frozen=True)
class Before:
    """The run before the fix: why it proves nothing, or else the tests that failed in it."""

    problem: str = ""
    names: tuple[str, ...] = ()


def failed_before(run: FileRun, kind: Runner, path: str) -> Before:
    """Judge the run before the fix."""
    cases, problem = _cases(run, kind, path)
    if problem:
        return Before(problem)
    failing = [case for case in cases if case.outcome in ("failed", "error")]
    if not failing:
        return Before(f"{path} passed before the fix, so it proves nothing")
    if any(unexpected(case, kind) for case in failing):
        said = f"{path} failed before the fix, but not in an expected way, so it proves nothing."
        return Before(said)
    return Before(names=tuple(case.name for case in failing))


def after_problem(run: FileRun, kind: Runner, path: str, failed: tuple[str, ...]) -> str:
    """Why the run after the fix does not show it fixed, or nothing."""
    cases, problem = _cases(run, kind, path)
    if problem:
        return problem
    if not run.passed or any(case.outcome in ("failed", "error") for case in cases):
        return f"{path} still fails after the fix"
    if all(case.outcome == "skipped" for case in cases):
        return f"{path}: {RAN_NONE}"
    passed = {case.name for case in cases if case.outcome == "passed"}
    for name in failed:
        if name not in passed:
            return f"{path}: {name} failed before the fix and did not run after it."
    return ""


def _cases(run: FileRun, kind: Runner, path: str) -> tuple[list[Case], str]:
    """The tests in the run's report, or why there are none to judge."""
    if run.problem:
        return [], run.problem
    cases = None if run.report is None else read_cases(run.report)
    if cases is None:
        return [], NO_REPORT.format(path=path, label=kind.name or kind.prefix)
    if not cases:
        return [], f"{path}: {RAN_NONE}"
    return cases, ""
