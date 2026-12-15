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

from vidhi.core.commands import APPROVE_SPEC, FIX
from vidhi.core.constants import STUCK_LABEL
from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import Ledger
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.project import Project
from vidhi.core.steps import MAX_FIX_ROUNDS
from vidhi.services.owner_commands import load_ledger


@dataclass(frozen=True)
class GateInput:
    """What every gate may look at: the step, its PR and the comments already on it.

    round_number is this run's round of the step (1 for the first); only the fix round cap
    reads it.
    """

    step: str
    github: GitHub
    project: Project
    pr: int
    comments: list[Comment]
    approvers: frozenset[str]
    round_number: int


Gate = Callable[[GateInput], str | None]


def _spec_approved(gate: GateInput) -> str | None:
    """The tests step waits for an approver's own /approve-spec.

    How: with no approver named, refuse and name the variable to set. Otherwise look for comments
    whose first line is exactly /approve-spec; one an approver wrote themselves passes (their
    login and no Claude footer, vidhi.core.owner). Every other approval, the agent App's or one
    Claude posted under an approver's login, is listed in the refusal as ignored with the reason,
    so the owner sees why it did not count.
    """
    if not gate.approvers:
        return (
            f"No approver is named, so no gate can pass. Set {gate.project.owner_variable} to "
            "the approvers' GitHub logins, separated by commas."
        )
    approvals = [c for c in gate.comments if _is_command(c.body, APPROVE_SPEC.word)]
    if any(is_approver_comment(c, gate.approvers) for c in approvals):
        return None
    ignored = "".join(
        f" (ignored {APPROVE_SPEC.word} from {c.author}: {not_approver_reason(c)})"
        for c in approvals
    )
    return f"Waiting for an approver's {APPROVE_SPEC.word} on PR {gate.pr}.{ignored}"


def _no_open_blocking_tests(gate: GateInput) -> str | None:
    """The implement step waits while the ledger has an open blocking test finding (T...)."""
    open_ids = open_blocking_tests(gate.github, gate.project, gate.pr)
    if open_ids:
        return f"Blocking test findings still open: {', '.join(open_ids)}. Triage them first."
    return None


def _no_open_disputes(gate: GateInput) -> str | None:
    """The fix step waits while any finding is disputed.

    Why: the owner can rule in as many comments as they like and pay for one fix round. The
    waiting rulings were applied just before the gates run (run_step), so this sees them.
    """
    disputed = load_ledger(gate.github, gate.project, gate.pr).disputed_ids()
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
        if is_approver_comment(c, gate.approvers) and c.body.strip() == FIX.word
    )
    if gate.round_number - MAX_FIX_ROUNDS <= owner_fixes:
        return None
    gate.github.add_labels(gate.pr, [STUCK_LABEL])
    gate.github.create_comment(
        gate.pr,
        f"Loop stopped after {MAX_FIX_ROUNDS} fix rounds. Owner: `{FIX.word}` for one more "
        "round, take the PR over, or close it.",
    )
    return f"Fix round cap reached; waiting for the owner's {FIX.word}."


# The gates of each step, in the order they are checked. A step not listed has no gate.
GATES: dict[str, tuple[Gate, ...]] = {
    "tests": (_spec_approved,),
    "implement": (_no_open_blocking_tests,),
    "fix": (_no_open_disputes, _within_fix_round_cap),
}


# Exempt from the argument limit: until the run context object lands, the GitHub client,
# project and comments travel separately; everything after them is named at every call.
def gate_refusal(  # noqa: PLR0913
    step: str,
    github: GitHub,
    project: Project,
    pr: int,
    comments: list[Comment],
    *,
    approvers: frozenset[str],
    round_number: int = 1,
) -> str | None:
    """Why the step may not start yet, or None if it may.

    Why here: harness-step checks before Claude runs, so no agent can skip a gate, and the same
    check holds on the owner's machine and in Actions. How: run the step's gates from GATES in
    order and return the first refusal.
    """
    gate = GateInput(step, github, project, pr, comments, approvers, round_number)
    for check in GATES.get(step, ()):
        refusal = check(gate)
        if refusal:
            return refusal
    return None


def _is_command(body: str, command: str) -> bool:
    """Whether the comment's first line is exactly this command, spaces around it aside.

    Why the whole first line: "I will /approve-spec tomorrow" must not pass a gate, and a command
    followed by a note on later lines still counts.
    """
    lines = body.strip().splitlines()
    return bool(lines) and lines[0].strip() == command


def open_blocking_tests(github: GitHub, project: Project, pr: int) -> list[str]:
    """The ids of the ledger's open blocking test findings (T...), in ledger order.

    Why: any of them blocks the freeze point (spec 002 AC12) and the implement gate, which names
    them. Only this project's ledger comment counts; no ledger means none.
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
