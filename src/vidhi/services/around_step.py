"""What happens on the PR just before and just after a step runs: the gates with their replies and
pins, and the checks on what the step produced.
"""

from pathlib import Path

from vidhi.adapters.git import commit_id
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.plan_gate import PLAN_STEP
from vidhi.core.steps import DESIGN_APPROVAL_STEPS, PLAN_APPROVAL_STEPS
from vidhi.services.design_comments import pin_approved_design, reply_to_empty_approvals
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.new_tests import check_new_tests
from vidhi.services.plan import (
    check_plan,
    mark_revisions_answered,
    pin_approved_plan,
    reply_to_empty_plan_approvals,
    reply_to_refused_revisions,
    waiting_revisions,
)


def pass_gates(gate: GateInput) -> str | None:
    """Check the step's gates, with what is posted around them.

    Early approvals are answered first, so the answer arrives even when the step is refused. A
    tests step that passed records the design and the plan that were approved.
    """
    if gate.step in DESIGN_APPROVAL_STEPS:
        reply_to_empty_approvals(gate.context, pr=gate.pr, comments=gate.comments)
    if gate.step in PLAN_APPROVAL_STEPS:
        reply_to_empty_plan_approvals(gate.context, pr=gate.pr, comments=gate.comments)
        reply_to_refused_revisions(gate.context, pr=gate.pr, comments=gate.comments)
    refusal = gate_refusal(gate)
    if refusal is None and gate.step == "tests":
        pin_approved_design(gate.context, pr=gate.pr, comments=gate.comments)
        pin_approved_plan(gate.context, pr=gate.pr, comments=gate.comments)
    return refusal


def commit_before(step: str, repo: Path | None) -> str:
    """The checkout's commit before a plan step, so its changes can be checked; else ""."""
    return commit_id(repo, "HEAD") if repo and step == PLAN_STEP else ""


def check_after(
    step: str, context: PrContext[GitHub], pr: int, repo: Path | None, before: str
) -> Outcome | None:
    """Check what a finished tests or plan step left behind; None when there is nothing to check."""
    if repo is None:
        return None
    if step == "tests":
        return check_new_tests(context.github, context.project, pr, repo)
    if step == PLAN_STEP:
        return check_plan(context.github, pr, repo, before=before)
    return None


def answer_after(gate: GateInput, checked: Outcome | None) -> None:
    """After a plan run that passed its checks, mark the requests that were waiting before it."""
    if gate.step != PLAN_STEP or (checked and checked.code):
        return
    waiting = waiting_revisions(gate.context, gate.comments).waiting
    mark_revisions_answered(gate.context, pr=gate.pr, waiting=waiting)
