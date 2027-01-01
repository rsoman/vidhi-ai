"""Says why an approval of a plan did not count when it was written."""

from vidhi.core.commands import APPROVE_PLAN, REVISE_PLAN, RUN_NEXT
from vidhi.core.github import Comment
from vidhi.core.next_step import dismiss
from vidhi.core.plan_standing import NOT_READ, PLAN_CHANGED, PlanStanding
from vidhi.core.risks import mixed_approval, not_shown, upholds_too


def _question_open(ids: tuple[str, ...]) -> str | None:
    """Why no approval counts while the owner has a question on a part, or None with no question."""
    if not ids:
        return None
    return f"This approval does not count while the question on {', '.join(ids)} is open."


def unanswered(numbers: tuple[int, ...]) -> str:
    """Which questions of the plan step are open, and what to do."""
    listed = ", ".join(map(str, numbers))
    one = len(numbers) == 1
    return (
        f"{'question' if one else 'questions'} {listed} "
        f"{'is' if one else 'are'} still open. Answer {'it' if one else 'them'} with "
        f"`{RUN_NEXT.word}`, then approve again."
    )


def _held_back(standing: PlanStanding) -> str:
    """What holds the plan back whatever the review said, or "". A risk that was never shown is
    the reason given before any other."""
    if standing.unshown:
        return not_shown(standing.unshown)
    if standing.incomplete:
        return standing.incomplete
    if not standing.open_questions:
        return ""
    return f"This approval does not count: {unanswered(standing.open_questions)}"


def early_approval(comment: Comment, at_the_time: PlanStanding, now: PlanStanding) -> str | None:
    """Why this approval did not count when it was written, or None. at_the_time is the standing
    from the comments up to this one."""
    if upholds_too(comment.body):
        return mixed_approval()
    held_back = _held_back(at_the_time)
    if held_back:
        return held_back
    if at_the_time.asking or at_the_time.version is None:
        return _question_open(at_the_time.asking)
    if not at_the_time.challenged:
        if not at_the_time.changed:
            return NOT_READ
        # An approval of a plan that was revised since needs no answer.
        return PLAN_CHANGED if now.version == at_the_time.version else None
    if at_the_time.revising:
        return (
            f"This approval does not count: a `{REVISE_PLAN.word}` request was waiting. Comment "
            f"`{APPROVE_PLAN.word}` once it is answered."
        )
    if now.version != at_the_time.version:
        # The plan was revised since, so the findings of today say nothing about this approval.
        return None
    ruled_later = {i for i, ruling in now.rulings.items() if ruling > comment.id}
    ids = sorted(ruled_later | set(now.unclosed))
    if not ids:
        return None
    named = ", ".join(ids)
    ways = "".join(f"\n{dismiss(i)}" for i in now.unclosed)
    return f"This approval does not count while plan findings are open ({named}).{ways}"
