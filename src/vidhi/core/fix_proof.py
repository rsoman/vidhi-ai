"""What a bug fix's test must show: an expected failure before the fix, and a pass after it."""

from vidhi.core.runners import Runner
from vidhi.core.test_runs import FileRun
from vidhi.core.test_verdict import NO_REPORT, RAN_NONE, Case, read_cases, unexpected


def before_problem(run: FileRun, kind: Runner, path: str) -> str:
    """Why the run before the fix proves nothing, or nothing."""
    cases, problem = _cases(run, kind, path)
    if problem:
        return problem
    failing = [case for case in cases if case.outcome in ("failed", "error")]
    if not failing:
        return f"{path} passed before the fix, so it proves nothing"
    if any(unexpected(case, kind) for case in failing):
        return f"{path} failed before the fix, but not in an expected way, so it proves nothing."
    return ""


def after_problem(run: FileRun, kind: Runner, path: str) -> str:
    """Why the run after the fix does not show it fixed, or nothing."""
    cases, problem = _cases(run, kind, path)
    if problem:
        return problem
    if not run.passed or any(case.outcome in ("failed", "error") for case in cases):
        return f"{path} still fails after the fix"
    if all(case.outcome == "skipped" for case in cases):
        return f"{path}: {RAN_NONE}"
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
