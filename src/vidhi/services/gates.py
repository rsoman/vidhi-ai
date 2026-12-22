"""The gates a step must pass before Claude runs: what each step waits for, and why.

Why apart from run_step: the gates are the rules the owner cares most about (who may approve, what
blocks the next step), so they sit in one short module that reads as a list of rules, and the step
runner only asks whether a refusal came back.

How it is laid out: each gate is a small function that gets the same `GateInput` and returns the
reason the step must wait, or None. `GATES` lists, per step, the gates in the order they are
checked; the first refusal wins. Adding a gate means writing one function and adding it to the
list, without touching the others.
"""

from collections.abc import Callable
from dataclasses import dataclass

from vidhi.core.commands import (
    APPROVE_DESIGN,
    APPROVE_PLAN,
    APPROVE_SPEC,
    FIX,
    REVISE_PLAN,
    is_command,
)
from vidhi.core.constants import SCREENS_LABEL, STUCK_LABEL
from vidhi.core.context import PrContext
from vidhi.core.design_gate import design_state
from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import Ledger
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.plan_gate import plan_state
from vidhi.core.project import Project
from vidhi.core.run_record import read_run_records
from vidhi.core.screens import ScreensCheck, screens_check
from vidhi.core.spec_pr import SPEC_REVIEW, is_spec_pr, open_blocking_findings
from vidhi.core.steps import MAX_FIX_ROUNDS
from vidhi.services.owner_commands import load_ledger
from vidhi.services.plan import plan_review_needed, waiting_revisions


@dataclass(frozen=True)
class GateInput:
    """What every gate may look at: the step, its PR and the comments already on it.

    context holds the project, its GitHub client and the approvers. round_number is this run's
    round of the step (1 for the first); only the fix round cap reads it.
    """

    step: str
    context: PrContext[GitHub]
    pr: int
    comments: list[Comment]
    round_number: int = 1


Gate = Callable[[GateInput], str | None]


def _spec_approved(gate: GateInput) -> str | None:
    """The design, plan and tests steps wait for an approver's own /approve-spec.

    How: with no approver named, refuse and name the variable to set. While QA's spec review has a
    blocking finding that is not closed, refuse and name it: no approval counts yet. Otherwise look
    for comments
    whose first line is exactly /approve-spec; one an approver wrote themselves passes (their
    login and no Claude footer, vidhi.core.owner). Every other approval, the agent App's or one
    Claude posted under an approver's login, is listed in the refusal as ignored with the reason,
    so the owner sees why it did not count.
    """
    if not gate.context.approvers:
        return (
            "No approver is named, so no gate can pass. Set "
            f"{gate.context.project.owner_variable} to the approvers' GitHub logins, separated "
            "by commas."
        )
    blocking = open_blocking_findings(
        load_ledger(gate.context.github, gate.context.project, gate.pr).findings
    )
    if blocking:
        return (
            f"PR {gate.pr} has blocking spec review findings still open: {', '.join(blocking)}. "
            f"An {APPROVE_SPEC.word} does not count until each is resolved or dismissed."
        )
    approvals = [c for c in gate.comments if is_command(c.body, APPROVE_SPEC.word)]
    if any(is_approver_comment(c, gate.context.approvers) for c in approvals):
        return None
    ignored = "".join(
        f" (ignored {APPROVE_SPEC.word} from {c.author}: {not_approver_reason(c)})"
        for c in approvals
    )
    return f"Waiting for an approver's {APPROVE_SPEC.word} on PR {gate.pr}.{ignored}"


def _screens(gate: GateInput) -> ScreensCheck:
    """Whether the PR changes screens now, from its labels and their history on GitHub.

    Why read it each time: a label added or taken off takes effect at the next run.
    """
    github = gate.context.github
    return screens_check(
        github.pull_request(gate.pr).labels, github.label_events(gate.pr), gate.context.approvers
    )


def _changes_screens(gate: GateInput) -> str | None:
    """The design step waits for the spec to say it changes screens: the `screens` label, applied
    by an approver (vidhi.core.screens).

    Why read it now: the label is looked at each time the step starts, so a label added or taken
    off after the ACs were approved takes effect at the next run. A label that did not count is
    named in the refusal, with who applied it, so the owner sees why.
    """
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
    """On a spec that changes screens, the tests step waits for an approved design.

    How: if someone who is not an approver changed an approver's `screens` label, refuse. A spec
    without a label an approver applied passes at once. Otherwise the latest design must exist and
    be approved (vidhi.core.design_gate); approvals that did not count are named in the refusal
    with the reason.
    """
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
    """The tests step waits for a finished plan, approved by an approver unless every spec on the
    PR says no plan review is needed."""
    context = gate.context
    state = plan_state(
        gate.comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )
    if state.version is None:
        return (
            f"No plan has been written yet on PR {gate.pr}, so the tests wait. Run the plan step."
        )
    if waiting_revisions(context, gate.comments).waiting:
        return (
            f"A {REVISE_PLAN.word} request is waiting on PR {gate.pr}, so no approval counts and "
            "the tests wait. Run the plan step to answer it."
        )
    if state.approval is not None or not plan_review_needed(context.github, gate.pr):
        return None
    ignored = "".join(f" ({reason})" for reason in state.ignored)
    return (
        f"Waiting for an approver's {APPROVE_PLAN.word} on the latest plan on PR {gate.pr}."
        f"{ignored}"
    )


def _not_a_spec_pr(gate: GateInput) -> str | None:
    """The lead engineer's review waits out a spec PR: QA's spec review takes its place."""
    if is_spec_pr(gate.context.github.changed_files(gate.pr)):
        return (
            f"PR {gate.pr} only changes specs and product pages, so QA reviews it instead of "
            f"the lead engineer. Run the {SPEC_REVIEW} step."
        )
    return None


def _bug_triaged(gate: GateInput) -> str | None:
    """The reproduction of a bug waits until its triage has finished, so the test is written for
    a named criterion."""
    records = read_run_records(
        gate.comments, project=gate.context.project.id, trusted=gate.context.trusted
    )
    if any(r.fields["step"] == "bug" and r.fields["outcome"] == "ok" for r in records):
        return None
    return f"Bug {gate.pr} has not been triaged yet. Run the bug step first."


def _no_open_blocking_tests(gate: GateInput) -> str | None:
    """The implement step waits while the ledger has an open blocking test finding (T...)."""
    open_ids = open_blocking_tests(gate.context.github, gate.context.project, gate.pr)
    if open_ids:
        return f"Blocking test findings still open: {', '.join(open_ids)}. Triage them first."
    return None


def _no_open_disputes(gate: GateInput) -> str | None:
    """The fix step waits while any finding is disputed.

    Why: the owner can rule in as many comments as they like and pay for one fix round. The
    waiting rulings were applied just before the gates run (run_step), so this sees them.
    """
    disputed = load_ledger(gate.context.github, gate.context.project, gate.pr).disputed_ids()
    if not disputed:
        return None
    return (
        f"Disputes still open on PR {gate.pr}: {', '.join(disputed)}. The fix round waits until "
        "an approver rules on each (/uphold <id> or /dismiss <id>), so every upheld "
        "finding is fixed in one round."
    )


def _within_fix_round_cap(gate: GateInput) -> str | None:
    """A fix round past the cap waits for an approver's /fix; one /fix allows one more round.

    How: count the comments that are exactly /fix and that an approver wrote themselves (the
    approvers never include a bot login, so only a person's own /fix counts). When the rounds
    past the cap outnumber them, label the PR stuck, say on it what the owner can do, and refuse.
    This gate writes to the PR, so it runs last, after every gate that only reads.
    """
    if gate.round_number <= MAX_FIX_ROUNDS:
        return None
    owner_fixes = sum(
        1
        for c in gate.comments
        if is_approver_comment(c, gate.context.approvers) and c.body.strip() == FIX.word
    )
    if gate.round_number - MAX_FIX_ROUNDS <= owner_fixes:
        return None
    gate.context.github.add_labels(gate.pr, [STUCK_LABEL])
    gate.context.github.create_comment(
        gate.pr,
        f"Loop stopped after {MAX_FIX_ROUNDS} fix rounds. Owner: `{FIX.word}` for one more "
        "round, take the PR over, or close it.",
    )
    return f"Fix round cap reached; waiting for the owner's {FIX.word}."


# The gates of each step, in the order they are checked. A step not listed has no gate.
GATES: dict[str, tuple[Gate, ...]] = {
    "design": (_spec_approved, _changes_screens),
    "plan": (_spec_approved, _design_approved),
    "tests": (_spec_approved, _design_approved, _plan_approved),
    "bug-repro": (_bug_triaged,),
    "implement": (_no_open_blocking_tests,),
    "review": (_not_a_spec_pr,),
    "fix": (_no_open_disputes, _within_fix_round_cap),
}


def gate_refusal(gate: GateInput) -> str | None:
    """Why the step may not start yet, or None if it may.

    Why here: harness-step checks before Claude runs, so no agent can skip a gate, and the same
    check holds on the owner's machine and in Actions. How: run the step's gates from GATES in
    order and return the first refusal.
    """
    for check in GATES.get(gate.step, ()):
        refusal = check(gate)
        if refusal:
            return refusal
    return None


def open_blocking_tests(github: GitHub, project: Project, pr: int) -> list[str]:
    """The ids of the ledger's open blocking test findings (T...), in ledger order.

    Why: any of them blocks the freeze point and the implement gate, which names them. Only this
    project's ledger comment counts; no ledger means none.
    """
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
