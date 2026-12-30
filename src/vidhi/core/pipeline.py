"""Works out the pipeline's next step from what is already on the PR."""

from vidhi.core.commands import (
    ALLOW_TEST_CHANGE,
    APPROVE_DESIGN,
    APPROVE_PLAN,
    APPROVE_SPEC,
    REVISE_PLAN,
    RUN_NEXT,
    WALKTHROUGH,
)
from vidhi.core.next_step import Stop, named
from vidhi.core.pipeline_state import Move, PrState
from vidhi.core.pipeline_stops import gate, rulings, still_open, stuck
from vidhi.core.pipeline_trigger import READY, Trigger, is_gate_comment, read_trigger
from vidhi.core.reviewed import looked_at, work_began_at
from vidhi.core.spec_approval import approve_again
from vidhi.core.spec_pr import (
    MAX_SPEC_ANSWERS,
    SPEC_ANSWER,
    SPEC_REVIEW,
    open_blocking_findings,
    spec_answers,
)
from vidhi.core.steps import (
    FINDING_STEPS,
    PAGE_STATUS,
    PLAN_CHALLENGE,
)

__all__ = ["READY", "Move", "PrState", "Trigger", "is_gate_comment", "next_move", "read_trigger"]

# The statuses of a spec finding the product owner still has to answer.
ANSWERABLE = ("open", "accepted", "upheld")


def _spec_review(state: PrState, fresh: bool) -> Move | None:
    """QA reviews a spec PR on each new commit; the product owner answers the open findings, and
    tries once more when the owner carries on."""
    if state.spec_pr and not state.ran_here(SPEC_REVIEW):
        if state.rounds_spent(SPEC_REVIEW, extra=1):
            left = [f for f in state.unclosed() if f.step == SPEC_REVIEW]
            return stuck("QA reviewed the spec as often as it may.", left, review=True)
        return Move(SPEC_REVIEW)
    waiting = [f for f in state.findings if f.step == SPEC_REVIEW and f.status in ANSWERABLE]
    if not waiting or not state.ok_runs(SPEC_REVIEW):
        return None
    tries = spec_answers(state.records)
    # The owner's ruling on a question earns one more answer, whatever was tried before it.
    ruled = tries == MAX_SPEC_ANSWERS and any(
        f.owner_decides and f.status == "upheld" for f in waiting
    )
    if ruled or tries == 0 or (tries < MAX_SPEC_ANSWERS and fresh):
        return Move(SPEC_ANSWER)
    return None


def _open_spec_findings(state: PrState) -> Move | None:
    """A stop while a blocking spec finding is open, because an approval does not count yet."""
    ids = open_blocking_findings(state.findings)
    found = [f for f in state.findings if f.id in ids]
    disputed = [f for f in found if f.status == "disputed"]
    if disputed:
        return rulings(disputed)
    if not found:
        return None
    if spec_answers(state.records) < MAX_SPEC_ANSWERS:
        why = (
            "An approval does not count while these findings are open. The product owner tries "
            f"once more:\n{named(found)}"
        )
        return gate(Stop((), why))
    needs = "\n".join(f"- {f.id} needs: {f.reply or 'an answer from the team'}" for f in found)
    why = f"The team tried twice and could not close it.\n{needs}"
    action = "Go on without each problem below, with the comment under it."
    return gate(Stop((action,), why, "itself", problems=tuple(found), way="dismiss"))


def _approvals(state: PrState, fresh: bool) -> Move | None:
    """The owner's gates before anything is built: the criteria, the design, the disputes."""
    waiting = [f for f in state.findings if f.waits_for_owner]
    if any(f.asks_owner for f in waiting):
        return rulings(waiting)
    move = _spec_review(state, fresh) or _open_spec_findings(state)
    if move:
        return move
    # While a drop is under way the plan step is changing the spec, so it is not asked for yet.
    if state.part_dropping:
        return rulings(waiting) if waiting else None
    if not state.bug and state.spec_changes:
        tested = bool(state.ok_runs("tests"))
        # Once the tests are written the build may edit the plan, and the approval stays given.
        approved = state.plan_approved or (tested and state.plan_accepted)
        stop = approve_again(state.spec_changes, plan_approved=approved, tested=tested)
        return gate(stop)
    if not state.bug and not state.spec_approved:
        action = f"Comment `{APPROVE_SPEC.word}` to approve the acceptance criteria."
        return gate(Stop((action,), "The spec is ready for you.", then="itself"))
    if state.screens and not state.design_approved:
        return _design(state)
    return rulings(waiting) if waiting else None


def _design(state: PrState) -> Move:
    """A stop until the design of the screens is posted and approved."""
    approve = f"Comment `{APPROVE_DESIGN.word}` to approve the design."
    if state.design_posted:
        return gate(Stop((approve,), "The design is ready for you.", then="itself"))
    make = "Run the design step in a claude.ai session."
    return gate(Stop((make, approve), "This spec changes screens.", then="itself"))


def _test_dispute(state: PrState, _fresh: bool) -> Move | None:
    """A stop while the owner has not answered a test dispute; once answered, its step again."""
    if state.resume:
        return Move(state.resume)
    if not state.disputed_tests:
        return None
    tests = "; ".join(state.disputed_tests)
    actions = (
        f"Comment `{ALLOW_TEST_CHANGE.word}` to let the team change {tests.rstrip('.')}.",
        f"Comment `{RUN_NEXT.word}` on the PR with another idea for the engineer.",
    )
    why = "The engineer says that a frozen test is wrong, and only you can change it."
    return gate(Stop(actions, why, then="itself"))


def _answer_findings(state: PrState, fresh: bool) -> Move | None:
    """Test findings are triaged as soon as they appear; accepted and upheld ones are fixed."""
    if any(i.startswith("T") for i in state.with_status("open")):
        return _triage(state, fresh)
    ids = state.build_findings("accepted", "upheld")
    if not ids:
        return None
    waiting = state.named(ids)
    if state.fix_rounds_spent():
        return stuck("The engineer used every fix round.", state.unclosed())
    if state.ran_here("fix") and not fresh:
        why = f"The fix step changed nothing. Still to fix:\n{waiting}"
        return Move(None, Stop((), why), quiet=True)
    return Move("fix")


def _triage(state: PrState, fresh: bool) -> Move:
    """Run triage, unless the latest findings were already triaged."""
    answered = state.last_index("triage") > state.last_index(*FINDING_STEPS)
    if answered and not fresh:
        found = state.picked(state.build_findings("open"))
        return gate(Stop((), "Findings are still open after triage.", problems=found))
    return Move("triage")


def _producing(state: PrState, step: str, fresh: bool) -> Move | None:
    """Run a step that writes commits once. It is not repeated unless the owner restarts it."""
    if not state.ok_runs(step):
        return Move(step)
    if work_began_at(state.records, step) == state.head:
        if fresh:
            return Move(step)
        return Move(None, Stop((), f"The {step} step pushed nothing."), quiet=True)
    return None


def _plan_first(state: PrState, _fresh: bool) -> Move | None:
    """Before the tests, the plan is written and, unless the spec says not, challenged by the lead
    engineer and approved by the owner."""
    if state.bug or state.frozen() or state.ok_runs("tests"):
        return None
    if _plan_owed(state):
        return Move("plan")
    if not state.plan_review or state.plan_approved:
        return None
    if state.plan_to_answer and not state.part_asking:
        if state.rounds_spent(PLAN_CHALLENGE, extra=1 + state.part_answered):
            left = [f for f in state.unclosed() if f.id in state.plan_to_answer]
            revise = f"Comment `{REVISE_PLAN.word}` to have the engineer answer the findings."
            return stuck("The plan was challenged as often as it may.", left, also=(revise,))
        return Move("plan")
    waits = state.part_asking or _only_held(state)
    if waits:
        return _part_question(waits)
    if not state.plan_challenged:
        return Move(PLAN_CHALLENGE)
    if state.plan_unclosed:
        action = f"Comment `{REVISE_PLAN.word}` to have the engineer answer the open findings."
        found = state.picked(state.plan_unclosed)
        return gate(Stop((action,), "The plan still has open findings.", "itself", problems=found))
    return _plan_to_approve(state)


def _plan_to_approve(state: PrState) -> Move:
    """A stop until the owner approves the plan."""
    action = (
        "Read the plan and the lead engineer's challenge of it, then comment "
        f"`{APPROVE_PLAN.word}` to approve the plan."
    )
    why = "The plan is ready for you."
    if state.plan_risks:
        why += " Read the list of proposed risks too: your approval accepts them."
    if state.plan_changed:
        why = f"The plan changed since you approved it. {why}"
    return gate(Stop((action,), why, then="itself"))


def _plan_owed(state: PrState) -> bool:
    """Whether the engineer has to write or change the plan before anyone reads it again."""
    owed = state.revision_waiting or state.plan_incomplete or state.part_due
    return not state.plan_posted or owed


def _only_held(state: PrState) -> tuple[str, ...]:
    """The findings left open, when every one of them waits for the owner's answer about a part."""
    open_ids = set(state.plan_unclosed)
    only = open_ids and open_ids <= set(state.part_held) and state.plan_challenged
    return state.part_held if only else ()


def _part_question(ids: tuple[str, ...]) -> Move:
    """A stop until the owner answers the question about a part of the plan."""
    action = f"Comment `{RUN_NEXT.word}` with the question's number and redesign, drop or accept."
    why = f"A part of the plan keeps going wrong, and the question on {', '.join(ids)} is yours."
    return gate(Stop((action,), why, then="itself"))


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
        why = "The tests were reviewed as often as they may and are not good to build on yet."
        return stuck(why, state.unclosed(), review=True)
    changed_since = state.last_index("triage", "fix") > state.last_index(check)
    if state.ran_here(check) and not changed_since and not fresh:
        found = state.picked(state.build_findings("open", "accepted", "upheld"))
        return gate(Stop((), f"The {check} step did not accept the tests.", problems=found))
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
                why = "The code was reviewed as often as it may."
                return stuck(why, state.unclosed(), review=True)
            return Move(step)
        if state.build_findings("open"):
            return _triage(state, fresh)
    if not state.ok_runs(PAGE_STATUS):
        return Move(PAGE_STATUS)
    return None


def _finish(state: PrState, _fresh: bool) -> Move:
    """Wait for the owner's merge; a walkthrough is only made when the owner asks. No PR is ready
    while a finding is open."""
    left = state.unclosed()
    if left:
        return still_open(left)
    action = (
        "Press **Merge pull request**. To have the change explained first, comment "
        f"`{WALKTHROUGH.word}`."
    )
    return Move(None, Stop((action,), "The PR is ready.", then="nothing"), ready=True)


def explain_first(missing: list[str], *, sent_back: bool, fresh: bool = False) -> Move:
    """The engineer's step that comes before a review while some code has no explanation. The
    engineer is sent back once, and then the owner is asked."""
    if sent_back and not fresh:
        named_places = "\n".join(missing)
        why = f"The engineer was sent back and some code still has no explanation:\n{named_places}"
        return gate(Stop((), why))
    return Move("triage")


# The stages in order; the first one with something to say decides.
STAGES = (_approvals, _test_dispute, _plan_first, _answer_findings, _freeze_tests, _build)


def next_move(state: PrState, fresh: bool = False) -> Move:
    """The next step for a PR, or why it is waiting. fresh allows repeating a step after the owner
    restarts.
    """
    for stage in STAGES:
        move = stage(state, fresh)
        if move:
            return move
    return _finish(state, fresh)
