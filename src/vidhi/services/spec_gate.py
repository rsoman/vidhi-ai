"""What a step waits for before the plan and the spec may be worked on: your approval of the
spec, and no choice still waiting for its challenge.
"""

from vidhi.core.choices import open_choice, plan_lapse
from vidhi.core.commands import APPROVE_SPEC, is_command
from vidhi.core.github import Comment
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.spec_approval import counting_approvals
from vidhi.core.spec_pr import open_blocking_findings
from vidhi.services.choices import waiting_choices
from vidhi.services.gate_input import GateInput
from vidhi.services.ledger_load import load_ledger
from vidhi.services.part_plan import part_choices
from vidhi.services.plan_work import work_on


def spec_approved(gate: GateInput) -> str | None:
    """Wait for an approver's own /approve-spec, and say why other approvals did not count."""
    if not gate.context.approvers:
        return (
            "No approver is named, so no gate can pass. Set "
            f"{gate.context.project.owner_variable} to the approvers' GitHub logins, separated "
            "by commas."
        )
    if gate.step == "plan" and changing_spec(gate):
        # The plan run is what changes the spec, so the approval cannot be asked for before it.
        return None
    blocking = open_blocking_findings(
        load_ledger(gate.context.github, gate.context.project, gate.pr).findings
    )
    if blocking:
        return (
            f"PR {gate.pr} has blocking spec review findings still open: {', '.join(blocking)}. "
            f"An {APPROVE_SPEC.word} does not count until each is resolved or dismissed."
        )
    context = gate.context
    approvals = counting_approvals(
        gate.comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )
    lapse = 0 if gate.step == "plan" else _lapse(gate)
    if any(approval.id > lapse for approval in approvals):
        return None
    ignored = "".join(
        f" (ignored {APPROVE_SPEC.word} from {c.author}: {_why_ignored(c, gate)})"
        for c in gate.comments
        if is_command(c.body, APPROVE_SPEC.word)
    )
    return f"Waiting for an approver's {APPROVE_SPEC.word} on PR {gate.pr}.{ignored}"


def _why_ignored(approval: Comment, gate: GateInput) -> str:
    """Why this spec approval did not count."""
    if not is_approver_comment(approval, gate.context.approvers):
        return not_approver_reason(approval)
    if approval.id <= part_choices(gate.context, gate.comments).spec_lapse:
        return "a part was dropped since"
    return "posted before QA's review finished with a finding open"


def changing_spec(gate: GateInput) -> bool:
    """Whether a plan run is in the middle of changing the spec."""
    dropping = part_choices(gate.context, gate.comments).dropping
    return dropping or work_on(gate.context, gate.comments) is not None


def no_choice_waiting(gate: GateInput) -> str | None:
    """Wait while a choice is still to be challenged or answered."""
    if waiting_choices(gate.context, gate.comments):
        return (
            f"A choice on PR {gate.pr} is still to be challenged. Comment `/run-next`, or run "
            "the choice-challenge step."
        )
    context = gate.context
    if gate.step != "plan" and open_choice(
        gate.comments, project=context.project.id, trusted=context.trusted
    ):
        return f"A choice on PR {gate.pr} waits for your answer."
    return None


def choice_waiting(gate: GateInput) -> str | None:
    """The choice challenge starts only when a choice waits for it."""
    if waiting_choices(gate.context, gate.comments):
        return None
    return f"No choice on PR {gate.pr} waits to be challenged."


def _lapse(gate: GateInput) -> int:
    """The comment that says a criterion changed, 0 when none does."""
    context = gate.context
    return plan_lapse(gate.comments, project=context.project.id, trusted=context.trusted)
