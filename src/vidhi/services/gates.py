"""What each step waits for before Claude runs. GATES lists each step's checks in order, and the
first that fails wins.
"""

from collections.abc import Callable
from dataclasses import dataclass

from vidhi.core.bug_triage import RISK_QUESTION, risk_waiting
from vidhi.core.commands import (
    APPROVE_DESIGN,
    APPROVE_PLAN,
    APPROVE_SPEC,
    REVISE_PLAN,
    is_command,
)
from vidhi.core.constants import SCREENS_LABEL
from vidhi.core.context import PrContext
from vidhi.core.design_gate import design_state
from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import Ledger
from vidhi.core.next_step import dismiss
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.plan_standing import PLAN_CHANGED
from vidhi.core.project import Project
from vidhi.core.run_record import read_run_records
from vidhi.core.screens import ScreensCheck, screens_check
from vidhi.core.spec_approval import counting_approvals
from vidhi.core.spec_pr import SPEC_REVIEW, SPEC_STEPS, is_spec_pr, open_blocking_findings
from vidhi.core.steps import ISSUE_STEPS, PAGE_STATUS, PLAN_CHALLENGE
from vidhi.services.fix_loop import fix_round_refusal
from vidhi.services.owner_commands import load_ledger
from vidhi.services.part_plan import part_choices
from vidhi.services.plan import current_standing, plan_review_needed, waiting_revisions
from vidhi.services.qa_gate import not_clean
from vidhi.services.ruling_gate import open_dispute, open_question


@dataclass(frozen=True)
class GateInput:
    """What every check may look at: the step, its PR and its comments."""

    step: str
    context: PrContext[GitHub]
    pr: int
    comments: list[Comment]
    round_number: int = 1
    # The PR's latest commit when the step started, "" for a step on an issue.
    head: str = ""


Gate = Callable[[GateInput], str | None]


def _spec_approved(gate: GateInput) -> str | None:
    """Wait for an approver's own /approve-spec, and say why other approvals did not count."""
    if not gate.context.approvers:
        return (
            "No approver is named, so no gate can pass. Set "
            f"{gate.context.project.owner_variable} to the approvers' GitHub logins, separated "
            "by commas."
        )
    if gate.step == "plan" and part_choices(gate.context, gate.comments).dropping:
        # A drop is what changes the spec, so the approval cannot be asked for before it.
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
    if counting_approvals(
        gate.comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    ):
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


def _screens(gate: GateInput) -> ScreensCheck:
    """Whether the PR changes screens, read fresh from its labels."""
    github = gate.context.github
    return screens_check(
        github.pull_request(gate.pr).labels, github.label_events(gate.pr), gate.context.approvers
    )


def _changes_screens(gate: GateInput) -> str | None:
    """The design step waits for an approver's screens label."""
    check = _screens(gate)
    if check.overridden:
        return f"PR {gate.pr}: {check.overridden}"
    if check.changes_screens:
        return None
    reason = f" ({check.ignored})" if check.ignored else ""
    return (
        f"PR {gate.pr} does not change screens, so there is nothing to design{reason}. An "
        f"approver puts the {SCREENS_LABEL} label on a spec PR that does."
    )


def _design_approved(gate: GateInput) -> str | None:
    """On a spec that changes screens, the tests step waits for an approved design."""
    screens = _screens(gate)
    if screens.overridden:
        return f"PR {gate.pr}: {screens.overridden}"
    if not screens.changes_screens:
        return None
    context = gate.context
    state = design_state(
        gate.comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )
    if state.version is None:
        return (
            f"No design has been posted yet on PR {gate.pr}, so the tests wait. Run the design "
            f"step, then an approver comments {APPROVE_DESIGN.word}."
        )
    if state.approval is not None:
        return None
    ignored = "".join(f" ({reason})" for reason in state.ignored)
    return (
        f"Waiting for an approver's {APPROVE_DESIGN.word} on the latest design on PR "
        f"{gate.pr}.{ignored}"
    )


def _plan_approved(gate: GateInput) -> str | None:
    """The tests step waits for a finished plan. Unless every spec on the PR says no plan review is
    needed, the lead engineer has challenged it and an approver approved it after that."""
    context = gate.context
    state = current_standing(context, pr=gate.pr, comments=gate.comments)
    if state.incomplete:
        return f"{state.incomplete} The tests wait."
    if state.version is None:
        return (
            f"No plan has been written yet on PR {gate.pr}, so the tests wait. Run the plan step."
        )
    if waiting_revisions(context, gate.comments).waiting:
        return (
            f"A {REVISE_PLAN.word} request is waiting on PR {gate.pr}, so no approval counts and "
            "the tests wait. Run the plan step to answer it."
        )
    if state.approved or not plan_review_needed(context.github, gate.pr):
        return None
    if not state.challenged:
        if state.changed:
            return PLAN_CHANGED
        return (
            f"The lead engineer has not read the latest plan on PR {gate.pr}, so no approval "
            f"counts. Run the {PLAN_CHALLENGE} step."
        )
    if state.unclosed:
        return (
            f"Plan findings are still open on PR {gate.pr}: {', '.join(state.unclosed)}. No "
            f"{APPROVE_PLAN.word} counts until each is closed."
            + "".join(f" {dismiss(finding)}" for finding in state.unclosed)
        )
    ignored = "".join(f" ({reason})" for reason in state.ignored)
    changed = "The plan changed since you approved it. " if state.lapsed else ""
    return (
        f"{changed}Waiting for an approver's {APPROVE_PLAN.word} on the latest plan on PR "
        f"{gate.pr}."
        f"{ignored}"
    )


def _plan_to_challenge(gate: GateInput) -> str | None:
    """The plan challenge waits for a finished plan that the lead engineer has not read yet."""
    context = gate.context
    state = current_standing(context, pr=gate.pr, comments=gate.comments)
    if state.version is None:
        return f"No plan has been written yet on PR {gate.pr}. Run the plan step first."
    if state.to_answer or state.incomplete or waiting_revisions(context, gate.comments).waiting:
        return f"The engineer has the plan on PR {gate.pr} to answer first. Run the plan step."
    if state.challenged:
        return f"The lead engineer has already read the latest plan on PR {gate.pr}."
    if not plan_review_needed(context.github, gate.pr):
        return f"The spec on PR {gate.pr} needs no plan review, so its plan is not challenged."
    return None


def _not_a_spec_pr(gate: GateInput) -> str | None:
    """The lead engineer's review waits out a spec PR: QA's spec review takes its place."""
    if is_spec_pr(gate.context.github.changed_files(gate.pr)):
        return (
            f"PR {gate.pr} only changes specs and product pages, so QA reviews it instead of "
            f"the lead engineer. Run the {SPEC_REVIEW} step."
        )
    return None


def _code_reviewed(gate: GateInput) -> str | None:
    """QA waits for a clean review of the current code, and the page status for both."""
    steps = ("review",) if gate.step == "qa" else ("review", "qa")
    return not_clean(gate.context, gate.pr, gate.comments, steps)


def _bug_triaged(gate: GateInput) -> str | None:
    """The reproduction of a bug waits until its triage has finished, so the test is written for
    a named criterion."""
    records = read_run_records(
        gate.comments, project=gate.context.project.id, trusted=gate.context.trusted
    )
    if any(r.fields["step"] == "bug" and r.fields["outcome"] == "ok" for r in records):
        return None
    return f"Bug {gate.pr} has not been triaged yet. Run the bug step first."


def _risk_answered(gate: GateInput) -> str | None:
    """The reproduction of a bug waits while triage's question about an accepted risk is open."""
    context = gate.context
    waiting = risk_waiting(
        gate.comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )
    return RISK_QUESTION if waiting else None


def _no_open_blocking_tests(gate: GateInput) -> str | None:
    """The implement step waits while the ledger has an open blocking test finding (T...)."""
    open_ids = open_blocking_tests(gate.context.github, gate.context.project, gate.pr)
    if open_ids:
        return f"Blocking test findings still open: {', '.join(open_ids)}. Triage them first."
    return None


def _no_open_disputes(gate: GateInput) -> str | None:
    """The fix step waits while any finding is disputed."""
    return open_dispute(gate.context, gate.pr)


def _within_fix_round_cap(gate: GateInput) -> str | None:
    """A fix round past the limit waits for an approver's /fix."""
    return fix_round_refusal(gate.context, gate.pr, gate.comments, gate.round_number)


# The gates of each step, in the order they are checked. A step not listed has no gate.
GATES: dict[str, tuple[Gate, ...]] = {
    "design": (_spec_approved, _changes_screens),
    "plan": (_spec_approved, _design_approved),
    PLAN_CHALLENGE: (_plan_to_challenge,),
    "tests": (_spec_approved, _design_approved, _plan_approved),
    "bug-repro": (_bug_triaged, _risk_answered),
    "implement": (_no_open_blocking_tests,),
    "review": (_not_a_spec_pr,),
    "qa": (_code_reviewed,),
    PAGE_STATUS: (_code_reviewed,),
    "fix": (_no_open_disputes, _within_fix_round_cap),
}


def gate_refusal(gate: GateInput) -> str | None:
    """Why the step may not start yet, or None."""
    if gate.step not in SPEC_STEPS | ISSUE_STEPS:
        question = open_question(gate.context, gate.pr)
        if question:
            return question
    for check in GATES.get(gate.step, ()):
        refusal = check(gate)
        if refusal:
            return refusal
    return None


def open_blocking_tests(github: GitHub, project: Project, pr: int) -> list[str]:
    """The ids of the open test findings that block."""
    for _, body in github.list_comments(pr):
        ledger = Ledger.from_comment(body, project=project.id)
        if ledger is not None:
            return [
                f.id
                for f in ledger.findings
                if f.id.startswith("T")
                and f.blocking
                and f.status not in ("resolved", "dismissed", "deferred")
            ]
    return []
