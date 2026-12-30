"""Where the spec, the plan, the tests and the code of a ticket stand."""

from vidhi.core.pipeline_state import PrState
from vidhi.core.steps import CHOICE_CHALLENGE, PAGE_STATUS, PLAN_CHALLENGE

SPEC_STEPS = {"issue", "spec", "spec-review", "spec-answer", "design"}
PLAN_STEPS = {"plan", PLAN_CHALLENGE, CHOICE_CHALLENGE}
TEST_STEPS = {"bug", "bug-repro", "bug-check", "tests", "review-tests"}
CODE_STEPS = {"implement", "fix", "triage", "review", "qa", "update", PAGE_STATUS}
NEEDS_APPROVAL = "needs your approval"


def phase_lines(
    state: PrState | None, *, running: str = "", waiting: bool = False, ready: bool = False
) -> list[str]:
    """One line for each phase the ticket has. running is the step that runs now, waiting is
    whether the team waits for the owner, and ready is whether only the merge is left."""
    state = state or PrState(spec_approved=False, head="")
    lines: list[str] = []
    if not state.bug:
        lines += [
            f"Spec: {_spec(state, running, waiting)}",
            f"Plan: {_plan(state, running, waiting)}",
        ]
    lines += [f"Tests: {_tests(state, running)}", f"Code: {_code(state, running, ready)}"]
    return lines


def done_lines(state: PrState) -> list[str]:
    """The phase lines of a ticket that is merged."""
    plan = "approved" if state.plan_review else "not needed"
    lines = [] if state.bug else ["Spec: approved", f"Plan: {plan}"]
    return [*lines, "Tests: done", "Code: done"]


def _spec(state: PrState, running: str, waiting: bool) -> str:
    """The spec's word."""
    if state.spec_approved:
        return "approved"
    if waiting:
        return NEEDS_APPROVAL
    return "working" if running in SPEC_STEPS or state.spec_pr else "not started"


def _plan(state: PrState, running: str, waiting: bool) -> str:
    """The plan's word."""
    if not state.plan_review:
        return "not needed"
    if state.plan_approved:
        return "approved"
    if not state.spec_approved:
        return "not started"
    if waiting:
        return NEEDS_APPROVAL
    return "working" if running in PLAN_STEPS or state.plan_posted else "not started"


def _tests(state: PrState, running: str) -> str:
    """The tests' word."""
    if state.frozen():
        return "done"
    started = any(state.ok_runs(step) for step in TEST_STEPS)
    return "working" if running in TEST_STEPS or started else "not started"


def _code(state: PrState, running: str, ready: bool) -> str:
    """The code's word."""
    if ready:
        return "done"
    started = any(state.ok_runs(step) for step in CODE_STEPS)
    return "working" if running in CODE_STEPS or started else "not started"
