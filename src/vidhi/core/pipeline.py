"""Works out the pipeline's next step from what is already on the PR."""

from dataclasses import dataclass, field

from vidhi.core.commands import APPROVE_DESIGN, APPROVE_PLAN, APPROVE_SPEC, FIX, REVISE_PLAN
from vidhi.core.ledger import Finding
from vidhi.core.markers import Marker
from vidhi.core.pipeline_trigger import READY, Trigger, is_gate_comment, read_trigger
from vidhi.core.reviewed import looked_at, work_began_at
from vidhi.core.spec_pr import SPEC_REVIEW, open_blocking_findings
from vidhi.core.steps import (
    FINDING_STEPS,
    FREEZE_STEPS,
    MAX_FIX_ROUNDS,
    PAGE_STATUS,
    PLAN_CHALLENGE,
)

__all__ = ["READY", "Move", "PrState", "Trigger", "is_gate_comment", "next_move", "read_trigger"]

# The statuses of a spec finding the product owner still has to answer.
ANSWERABLE = ("open", "accepted", "upheld")


@dataclass(frozen=True)
class PrState:
    """What is known about one PR when choosing the next step."""

    spec_approved: bool
    head: str
    screens: bool = False
    design_posted: bool = False
    design_approved: bool = False
    bug: bool = False
    records: list[Marker] = field(default_factory=list[Marker])
    findings: tuple[Finding, ...] = ()
    walkthrough_heads: frozenset[str] = frozenset()
    fixes: int = 0
    spec_pr: bool = False
    plan_posted: bool = False
    plan_approved: bool = False
    # False when the spec says the owner need not approve the plan.
    plan_review: bool = True
    revision_waiting: bool = False
    # Whether the lead engineer has read the latest plan, and the plan findings by what they need.
    plan_challenged: bool = False
    plan_to_answer: tuple[str, ...] = ()
    plan_unclosed: tuple[str, ...] = ()

    def ok_runs(self, step: str) -> list[Marker]:
        """The runs of a step that finished, oldest first; a failed run counts as not done."""
        return [r for r in self.records if r.fields["step"] == step and r.fields["outcome"] == "ok"]

    def ran_here(self, step: str) -> bool:
        """Whether the step finished on the PR's current commit."""
        return any(r.fields.get("head") == self.head for r in self.ok_runs(step))

    def with_status(self, *statuses: str) -> list[str]:
        """The ids of the findings with one of these statuses."""
        return [f.id for f in self.findings if f.status in statuses]

    def build_findings(self, *statuses: str) -> list[str]:
        """The ids of the findings with one of these statuses, without those about the plan."""
        ours = [f.id for f in self.findings if f.step != PLAN_CHALLENGE]
        return [i for i in self.with_status(*statuses) if i in ours]

    def last_index(self, *steps: str) -> int:
        """Where in the records the latest finished run of any of these steps is, -1 if none."""
        found = [
            i
            for i, r in enumerate(self.records)
            if r.fields["step"] in steps and r.fields["outcome"] == "ok"
        ]
        return found[-1] if found else -1

    def frozen(self) -> bool:
        """Whether the tests were reviewed and may no longer change."""
        return any(
            r.fields["step"] in FREEZE_STEPS and r.fields.get("freeze") for r in self.records
        )

    def rounds_spent(self, step: str, extra: int = 0) -> bool:
        """Whether a step already ran as often as the round cap allows (plus the owner's /fix)."""
        return len(self.ok_runs(step)) >= MAX_FIX_ROUNDS + extra + self.fixes

    def fix_rounds_spent(self) -> bool:
        """Whether the engineer had every fix round, those the owner added included."""
        rounds = [r for r in self.records if r.fields["step"] == "fix"]
        return len(rounds) >= MAX_FIX_ROUNDS + self.fixes


@dataclass(frozen=True)
class Move:
    """What comes next: a step to run, or a stop that says what the owner needs to do."""

    step: str | None
    message: str = ""
    ready: bool = False
    # Whether the step before this stop may have left no word for the owner.
    quiet: bool = False


def _gate(message: str) -> Move:
    """A stop that waits for the owner."""
    return Move(None, message)


def _stuck(what: str) -> Move:
    """A stop at a round cap, naming the command that allows one more round."""
    return _gate(f"{what} Comment `{FIX.word}` for one more round, take the PR over, or close it.")


def _spec_review(state: PrState) -> Move | None:
    """QA reviews a spec PR on each new commit; the product owner answers the open findings."""
    if state.spec_pr and not state.ran_here(SPEC_REVIEW):
        if state.rounds_spent(SPEC_REVIEW, extra=1):
            return _stuck("The spec review round cap was reached.")
        return Move(SPEC_REVIEW)
    waiting = [f.id for f in state.findings if f.step == SPEC_REVIEW and f.status in ANSWERABLE]
    if waiting and state.last_index("spec-answer") < state.last_index(SPEC_REVIEW):
        return Move("spec-answer")
    return None


def _approvals(state: PrState, _fresh: bool) -> Move | None:
    """The owner's gates before anything is built: the criteria, the design, the disputes."""
    review = _spec_review(state)
    if review:
        return review
    blocking = open_blocking_findings(state.findings)
    if blocking:
        ids = ", ".join(blocking)
        disputed = state.with_status("disputed")
        what = "Rule on the disputed ones with `/uphold <id>` or `/dismiss <id>`."
        return _gate(
            f"An approval does not count while blocking spec findings are open ({ids}). "
            + (what if disputed else "The product owner has to answer them first (spec-answer).")
        )
    if not state.bug and not state.spec_approved:
        return _gate(f"Approve the acceptance criteria: comment `{APPROVE_SPEC.word}`.")
    if state.screens and not state.design_approved:
        if not state.design_posted:
            return _gate(
                "This spec changes screens. Run the design step in a claude.ai session, then "
                f"comment `{APPROVE_DESIGN.word}`."
            )
        return _gate(f"Approve the design: comment `{APPROVE_DESIGN.word}`.")
    disputed = state.with_status("disputed")
    if disputed:
        return _gate(
            f"Rule on the disputed findings ({', '.join(disputed)}) with `/uphold <id>` or "
            "`/dismiss <id>`."
        )
    return None


def _answer_findings(state: PrState, fresh: bool) -> Move | None:
    """Test findings are triaged as soon as they appear; accepted and upheld ones are fixed."""
    if any(i.startswith("T") for i in state.with_status("open")):
        return _triage(state, fresh)
    waiting = state.build_findings("accepted", "upheld")
    if not waiting:
        return None
    if state.fix_rounds_spent():
        return _stuck(f"Fix round cap reached with {', '.join(waiting)} still to fix.")
    if state.ran_here("fix") and not fresh:
        return _gate(f"The fix step changed nothing; {', '.join(waiting)} still to fix.")
    return Move("fix")


def _triage(state: PrState, fresh: bool) -> Move:
    """Run triage, unless the latest findings were already triaged."""
    answered = state.last_index("triage") > state.last_index(*FINDING_STEPS)
    if answered and not fresh:
        return _gate("Findings are still open after triage. See the findings on the PR.")
    return Move("triage")


def _producing(state: PrState, step: str, fresh: bool) -> Move | None:
    """Run a step that writes commits once. It is not repeated unless the owner restarts it."""
    if not state.ok_runs(step):
        return Move(step)
    if work_began_at(state.records, step) == state.head:
        if fresh:
            return Move(step)
        return Move(None, f"The {step} step pushed nothing.", quiet=True)
    return None


def _plan_first(state: PrState, _fresh: bool) -> Move | None:
    """Before the tests, the plan is written and, unless the spec says not, challenged by the lead
    engineer and approved by the owner."""
    if state.bug or state.frozen() or state.ok_runs("tests"):
        return None
    if not state.plan_posted or state.revision_waiting:
        return Move("plan")
    if not state.plan_review or state.plan_approved:
        return None
    if state.plan_to_answer:
        if state.rounds_spent(PLAN_CHALLENGE, extra=1):
            ids = ", ".join(state.plan_to_answer)
            return _stuck(f"Plan challenge round cap reached with {ids} still open.")
        return Move("plan")
    if not state.plan_challenged:
        return Move(PLAN_CHALLENGE)
    if state.plan_unclosed:
        return _gate(
            f"Plan findings are still open ({', '.join(state.plan_unclosed)}). Comment "
            f"`{REVISE_PLAN.word}` to have the engineer answer them."
        )
    return _gate(
        "Read the plan and the lead engineer's challenge of it, then approve the plan: comment "
        f"`{APPROVE_PLAN.word}`."
    )


def _freeze_tests(state: PrState, fresh: bool) -> Move | None:
    """Before any code, the tests are written, then reviewed until they are frozen."""
    if state.frozen():
        return None
    check = "bug-check" if state.bug else "review-tests"
    if not state.bug:
        tests = _producing(state, "tests", fresh)
        if tests:
            return tests
    if state.rounds_spent(check, extra=1):
        return _stuck("The tests were not frozen within the round cap.")
    changed_since = state.last_index("triage", "fix") > state.last_index(check)
    if state.ran_here(check) and not changed_since and not fresh:
        return _gate(f"The {check} step did not freeze the tests. Read its findings on the PR.")
    return Move(check)


def _build(state: PrState, fresh: bool) -> Move | None:
    """Write the code, then have it reviewed and accepted on the commit as it is now."""
    code = _producing(state, "implement", fresh)
    if code:
        return code
    # QA reads only code whose review has nothing open.
    for step in ("review", "qa"):
        if not looked_at(state.records, step, state.head):
            if step == "review" and state.rounds_spent(step, extra=1):
                return _stuck("Review round cap reached.")
            return Move(step)
        if state.build_findings("open"):
            return _triage(state, fresh)
    if not state.ok_runs(PAGE_STATUS):
        return Move(PAGE_STATUS)
    return None


def _finish(state: PrState, fresh: bool) -> Move:
    """Explain the finished PR, then wait for the owner's merge."""
    if state.head in state.walkthrough_heads:
        return Move(None, "The PR is ready: read the walkthrough and merge it.", ready=True)
    if state.ran_here("walkthrough") and not fresh:
        return _gate("The walkthrough step posted no walkthrough for this commit.")
    return Move("walkthrough")


def explain_first(state: PrState, review: str, fresh: bool = False) -> Move:
    """The engineer's step that comes before a review while some code has no explanation."""
    step = "fix" if review == "review" else "triage"
    last = state.records[-1].fields if state.records else {}
    if last.get("step") == step and last.get("outcome") == "ok" and not fresh:
        return _gate(
            f"Some Python code still has no explanation after the {step} step. The harness's "
            "comment on the PR names it."
        )
    if step == "fix" and state.fix_rounds_spent():
        return _stuck("Fix round cap reached with some Python code still not explained.")
    return Move(step)


# The stages in order; the first one with something to say decides.
STAGES = (_approvals, _plan_first, _answer_findings, _freeze_tests, _build)


def next_move(state: PrState, fresh: bool = False) -> Move:
    """The next step for a PR, or why it is waiting. fresh allows repeating a step after the owner
    restarts.
    """
    for stage in STAGES:
        move = stage(state, fresh)
        if move:
            return move
    return _finish(state, fresh)
