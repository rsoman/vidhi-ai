"""The message that tells the owner what to do when the team stops."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import Literal

from vidhi.core.commands import DEFER, DISMISS, FIX, RUN_NEXT
from vidhi.core.constants import NEEDS_HUMAN_LABEL, STUCK_LABEL
from vidhi.core.ledger import Finding
from vidhi.core.steps import PLAN_CHALLENGE

HEADING = "What you do now"
# A finding is shown on one line that is no longer than this.
FINDING_LENGTH = 150


@dataclass(frozen=True)
class Stop:
    """Why the team stopped and what the owner does now. then says what comes after the actions:
    "run-next" when the owner has to ask to carry on, "itself" when the last action does that, and
    "nothing" when the team is finished."""

    actions: tuple[str, ...]
    why: str = ""
    then: Literal["run-next", "itself", "nothing"] = "run-next"
    # What the owner tells the team, such as "Answer the team's questions". It goes into the same
    # comment that carries on.
    answer: str = ""
    # What such an answer looks like, such as "1 yes, 2 b".
    example: str = ""

    def __post_init__(self) -> None:
        """Refuse a stop that leaves the owner with nothing to do."""
        if not self.actions and self.then != "run-next":
            raise ValueError("A stop must say what the owner does")

    def because(self, more: str) -> "Stop":
        """The same stop with more words in its reason."""
        return replace(self, why=f"{self.why}\n\n{more}".strip()) if more else self


def unreadable(error: Exception) -> Stop:
    """The stop when the findings list on the PR is broken."""
    action = (
        "Put the team's findings comment on the PR back as it was: press **edited** on it and copy "
        "the version before."
    )
    return Stop((action,), f"The findings list could not be read: {error}")


def team_asks(labels: Iterable[str], last: str, example: Callable[[], str]) -> Stop | None:
    """The stop the team asked for with a label, or None. last is the team's last message, and
    example gives an answer to its open questions."""
    if STUCK_LABEL in labels:
        action = f"Comment `{FIX.word}` to allow one more round, or close this to end the work."
        why = "The same problem keeps coming back."
        return Stop((action,), why, then="itself").because(last)
    if NEEDS_HUMAN_LABEL in labels:
        return Stop((), last, answer="Answer the team's questions", example=example())
    return None


def for_pipeline(stop: Stop) -> str:
    """The message for work that runs on GitHub."""
    word = f"`{RUN_NEXT.word}`"
    last = f"Comment {word} to carry on."
    if stop.answer:
        example = f", for example {word} {stop.example}" if stop.example else ""
        last = f"{stop.answer} in one comment that starts with {word}{example}."
    return _message(stop, [last])


def for_computer(stop: Stop, number: int) -> str:
    """The message for work the owner runs on their own computer."""
    last = [f"Run `/vidhi:run {number}` in Claude Code to carry on."]
    if stop.answer:
        example = f", for example {stop.example}" if stop.example else ""
        last = [f"{stop.answer} in a comment here{example}.", *last]
    # On the computer no comment carries on by itself.
    return _message(replace(stop, then="run-next") if stop.then == "itself" else stop, last)


def named(findings: Iterable[Finding]) -> str:
    """Each finding on a line of its own, with its id and what is wrong."""
    return "\n".join(f"- {one_line(finding)}" for finding in findings)


def dismiss(finding_id: str) -> str:
    """The comment that closes a plan finding."""
    return f"Comment `{DISMISS.word} {finding_id}` to close it."


def way_out(finding: Finding) -> str:
    """The comment that moves one finding out of the way."""
    if finding.step == PLAN_CHALLENGE:
        return dismiss(finding.id)
    return f"Comment `{DEFER.word} {finding.id}` to put it off."


def one_line(finding: Finding) -> str:
    """The finding's id and what is wrong, cut when it is long."""
    text = " ".join(finding.evidence.split())
    if len(text) > FINDING_LENGTH:
        text = text[: FINDING_LENGTH - 3].rstrip() + "..."
    return f"{finding.id}: {text}"


def _message(stop: Stop, last: list[str]) -> str:
    """The heading, the actions in the order to do them, and the reason."""
    actions = [*stop.actions, *(last if stop.then == "run-next" else [])]
    if len(actions) > 1:
        actions = [f"{number}. {action}" for number, action in enumerate(actions, 1)]
    why = f"\n\nWhy: {stop.why}" if stop.why else ""
    return f"{HEADING}\n\n" + "\n".join(actions) + why
