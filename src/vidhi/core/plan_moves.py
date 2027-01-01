"""The pipeline's moves before any test is written: the plan, its challenge and your approval."""

from vidhi.core.commands import APPROVE_PLAN, REVISE_PLAN, RUN_NEXT
from vidhi.core.next_step import Stop
from vidhi.core.pipeline_state import Move, PrState
from vidhi.core.pipeline_stops import gate, stuck
from vidhi.core.steps import CHOICE_CHALLENGE, PLAN_CHALLENGE


def plan_first(state: PrState, _fresh: bool) -> Move | None:
    """Before the tests, the plan is written and, unless the spec says not, challenged by the lead
    engineer and approved by the owner."""
    tested = state.frozen() or state.ok_runs("tests")
    if state.bug or (tested and not state.replanning):
        return None
    if state.choices_waiting:
        return Move(CHOICE_CHALLENGE)
    # An open choice comes first: a run before the answer would only ask it again.
    if state.choice_open and not (state.answer_due or state.part_due):
        return _choice_question()
    if _plan_owed(state):
        return Move("plan")
    if not state.plan_review or state.plan_approved:
        # A revision that only asked a question is not settled, whatever approval still stands.
        return _open_question() if state.replanning and state.plan_questions else None
    if state.plan_to_answer and not state.part_asking:
        return _answer_challenge(state)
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


def _open_question() -> Move:
    """A stop until the owner answers the plan step's question."""
    action = f"Answer the question with `{RUN_NEXT.word}`, its number and your answer."
    return gate(Stop((action,), "A question of the plan waits for your answer.", "itself"))


def _choice_question() -> Move:
    """A stop until the owner answers the choice."""
    action = f"Answer the choice with `{RUN_NEXT.word}`, its number and a letter."
    return gate(Stop((action,), "A choice waits for your answer.", "itself"))


def _answer_challenge(state: PrState) -> Move:
    """The engineer answers the challenge, as often as it may."""
    if state.rounds_spent(PLAN_CHALLENGE, extra=1 + state.part_answered):
        left = [f for f in state.unclosed() if f.id in state.plan_to_answer]
        revise = f"Comment `{REVISE_PLAN.word}` to have the engineer answer the findings."
        return stuck("The plan was challenged as often as it may.", left, also=(revise,))
    return Move("plan")


def _plan_to_approve(state: PrState) -> Move:
    """A stop until the owner approves the plan, or first answers its question."""
    if state.plan_questions:
        return _open_question()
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
    changing = state.part_due or state.answer_due or state.plan_work_open
    owed = state.revision_waiting or state.plan_incomplete or changing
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
