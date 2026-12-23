"""The stops the pipeline makes that name findings, with the comments the owner can choose."""

from vidhi.core.commands import DEFER, DISMISS, FIX, UPHOLD
from vidhi.core.ledger import Finding
from vidhi.core.next_step import Stop, named, one_line
from vidhi.core.pipeline_state import Move
from vidhi.core.steps import PLAN_CHALLENGE


def gate(stop: Stop) -> Move:
    """A stop that waits for the owner."""
    return Move(None, stop)


def stuck(why: str, left: list[Finding] | None = None, *, review: bool = False) -> Move:
    """A stop at a round cap, naming the command that allows one more round. Each finding left is
    named with the command that puts it off. review marks a limit on reviews, where putting the
    findings off is not enough, because the latest commit still needs a review."""
    action = f"Comment `{FIX.word}` to allow one more round, or close the PR to end the work."
    left = [f for f in left or [] if f.step != PLAN_CHALLENGE]
    if left:
        why = f"{why} Still open:\n{named(left)}"
        if review:
            why += f"\nThe latest commit still needs `{FIX.word}` for a new review."
    return gate(Stop((action, *map(put_off, left)), why, then="itself"))


def put_off(finding: Finding) -> str:
    """The comment that puts one finding off."""
    return f"Comment `{DEFER.word} {finding.id}` to put it off."


def rulings(waiting: list[Finding]) -> Move:
    """A stop until the owner has decided each of these findings."""
    whys = {
        True: "Only you can decide what the review asks here.",
        False: "The team disputes what the review found, and you decide.",
    }
    why = " ".join(whys[asks] for asks in whys if any(f.asks_owner == asks for f in waiting))
    return gate(Stop(tuple(map(ruling, waiting)), why, then="itself"))


def ruling(finding: Finding) -> str:
    """The two comments the owner can choose from for one finding."""
    if finding.asks_owner:
        return (
            f"Comment `{DISMISS.word} {finding.id}` to let it stand or `{UPHOLD.word} "
            f"{finding.id}` to have it undone ({one_line(finding)})."
        )
    return (
        f"Comment `{UPHOLD.word} {finding.id}` to have it fixed or `{DISMISS.word} {finding.id}` "
        f"to close it ({one_line(finding)})."
    )


def still_open(left: list[Finding]) -> Move:
    """A stop for a PR that has nothing left to run but a finding that is not closed."""
    actions = [
        f"Comment `{DISMISS.word} {f.id}` to close it." if f.step == PLAN_CHALLENGE else put_off(f)
        for f in left
    ]
    why = f"These findings are still open:\n{named(left)}"
    return gate(Stop(tuple(actions), why, then="itself"))
