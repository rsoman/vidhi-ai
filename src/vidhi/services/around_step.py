"""What happens on the PR just before and just after a step runs: the gates with their replies and
pins, and the checks on what the step produced.
"""

from pathlib import Path

from vidhi.adapters.git import commit_id
from vidhi.core.outcome import Outcome
from vidhi.core.plan_gate import PLAN_STEP
from vidhi.core.spec_pr import SPEC_REVIEW
from vidhi.core.steps import CODE_STEPS, DESIGN_APPROVAL_STEPS, PLAN_APPROVAL_STEPS, PLAN_CHALLENGE
from vidhi.services.answer_check import TRIAGE_QUESTIONS, check_answers
from vidhi.services.design_comments import pin_approved_design, reply_to_empty_approvals
from vidhi.services.early_spec_approval import answer_early_approvals
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.new_tests import check_new_tests
from vidhi.services.owner_commands import load_ledger
from vidhi.services.plan import (
    check_plan,
    mark_revisions_answered,
    pin_approved_plan,
    reply_to_early_approvals,
    reply_to_empty_plan_approvals,
    reply_to_refused_revisions,
    waiting_revisions,
)
from vidhi.services.plan_challenge import Before, close_challenge
from vidhi.services.self_check import before_code, check_self_check


def pass_gates(gate: GateInput) -> str | None:
    """Check the step's gates, and post the replies and records that go with them."""
    if gate.step in DESIGN_APPROVAL_STEPS:
        reply_to_empty_approvals(gate.context, pr=gate.pr, comments=gate.comments)
    if gate.step in PLAN_APPROVAL_STEPS:
        reply_to_empty_plan_approvals(gate.context, pr=gate.pr, comments=gate.comments)
        reply_to_early_approvals(gate.context, pr=gate.pr, comments=gate.comments)
        reply_to_refused_revisions(gate.context, pr=gate.pr, comments=gate.comments)
    refusal = gate_refusal(gate)
    if refusal is None and gate.step == "tests":
        pin_approved_design(gate.context, pr=gate.pr, comments=gate.comments)
        pin_approved_plan(gate.context, pr=gate.pr, comments=gate.comments)
    return refusal


def look_before(gate: GateInput, repo: Path | None) -> Before:
    """Remember what the checks after the step compare with."""
    if gate.step == PLAN_STEP and repo:
        return Before(commit=commit_id(repo, "HEAD"))
    if gate.step in CODE_STEPS and repo:
        return before_code(gate.context, gate.pr, step=gate.step, comments=gate.comments)
    if gate.step == "bug":
        return Before(last_comment=max((c.id for c in gate.comments), default=0))
    if gate.step == PLAN_CHALLENGE:
        findings = load_ledger(gate.context.github, gate.context.project, gate.pr)
        return Before(findings=findings, last_comment=max(c.id for c in gate.comments))
    return Before()


def check_after(
    gate: GateInput, repo: Path | None, before: Before, *, finished: bool
) -> Outcome | None:
    """Check what the step left behind; None when there is nothing to check. A plan
    challenge, a build and a fix can leave something to clean up when Claude did not finish."""
    if gate.step == PLAN_CHALLENGE:
        return close_challenge(gate.context, gate.pr, before=before, finished=finished)
    if gate.step in CODE_STEPS and repo:
        return check_self_check(gate.context, gate.pr, repo, before=before, finished=finished)
    if not finished:
        return None
    if gate.step == "bug":
        last = before.last_comment
        return check_answers(gate.context, gate.pr, TRIAGE_QUESTIONS, last_comment=last)
    if repo is None:
        return None
    if gate.step == "tests":
        return check_new_tests(gate.context.github, gate.context.project, gate.pr, repo)
    if gate.step == PLAN_STEP:
        return check_plan(gate.context, gate.pr, repo, before=before.commit)
    return None


def answer_after(gate: GateInput, checked: Outcome | None) -> None:
    """After a run that finished and passed its checks, answer the owner's comments it settled:
    requests to revise the plan, or spec approvals that came before QA's review ended."""
    if checked and checked.code:
        return
    if gate.step == PLAN_STEP:
        waiting = waiting_revisions(gate.context, gate.comments).waiting
        mark_revisions_answered(gate.context, pr=gate.pr, waiting=waiting)
    if gate.step == SPEC_REVIEW:
        answer_early_approvals(gate.context, pr=gate.pr)
