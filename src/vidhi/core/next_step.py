"""The message that tells the owner what to do when the team stops."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import Literal

from vidhi.core.commands import DISMISS, FIX, RUN_NEXT
from vidhi.core.constants import NEEDS_HUMAN_LABEL, STUCK_LABEL
from vidhi.core.ledger import Finding
from vidhi.core.problem_text import explain, in_sentences, title_of
from vidhi.core.team_message import YOUR_TURN

HEADING = "What you do now"
# The most characters of a comment that the problems may fill, so that GitHub keeps the comment.
MOST_TEXT = 60_000
NO_REASON = "The team stopped and gave no reason."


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
    # The problems the owner rules on, each explained under the actions.
    problems: tuple[Finding, ...] = ()
    # Where the findings list and the run of the team are, when known.
    findings_url: str = ""
    run_url: str = ""
    # "dismiss" when the only way past a problem is the comment that goes on without it.
    way: str = ""

    def __post_init__(self) -> None:
        """Refuse a stop that leaves the owner with nothing to do."""
        if not self.actions and self.then != "run-next":
            raise ValueError("A stop must say what the owner does")

    def because(self, more: str) -> "Stop":
        """The same stop with more words in its reason."""
        return replace(self, why=f"{self.why}\n\n{more}".strip()) if more else self

    def heard(self, last: str) -> "Stop":
        """The same stop with the team's last message as the reason, in whole sentences, or the
        words that say the team gave none."""
        text, cut = in_sentences(last)
        run = f" Its run: {self.run_url}" if self.run_url else ""
        if not text:
            return self.because(f"{NO_REASON}{run}")
        more = f" The whole message is in the run: {self.run_url}" if cut and self.run_url else ""
        return self.because(f"{text}{more}")


def unreadable(error: Exception) -> Stop:
    """The stop when the findings list on the PR is broken."""
    action = (
        "Put the team's findings comment on the PR back as it was: press **edited** on it and copy "
        "the version before."
    )
    return Stop((action,), f"The findings list could not be read: {error}")


def team_asks(
    labels: Iterable[str],
    last: str,
    example: Callable[[], str],
    questions: Callable[[], str] = lambda: "",
    run_url: str = "",
) -> Stop | None:
    """The stop the team asked for with a label, or None. last is the team's last message,
    example gives an answer to its open questions and questions their text."""
    if STUCK_LABEL in labels:
        action = f"Comment `{FIX.word}` to allow one more round, or close this to end the work."
        why = "The same problem keeps coming back."
        return Stop((action,), why, then="itself")
    if NEEDS_HUMAN_LABEL in labels:
        asked = Stop((), "", answer="Answer the team's questions", example=example())
        asked = replace(asked, run_url=run_url)
        return asked.because(questions()) if questions() else asked.heard(last)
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
    """Each finding on a line of its own, with its id and its title."""
    return "\n".join(f"- {one_line(finding)}" for finding in findings)


def dismiss(finding_id: str) -> str:
    """The comment that closes a plan finding."""
    return f"Comment `{DISMISS.word} {finding_id}` to close it."


def one_line(finding: Finding) -> str:
    """The finding's id and its title, which is its first sentence when it has none."""
    return f"{finding.id}: {title_of(finding)}"


def _message(stop: Stop, last: list[str]) -> str:
    """The state line, the heading, the actions in the order to do them, the problems and the
    reason."""
    actions = [*stop.actions, *(last if stop.then == "run-next" else [])]
    if len(actions) > 1:
        actions = [f"{number}. {action}" for number, action in enumerate(actions, 1)]
    why = f"\n\nWhy: {stop.why}" if stop.why else ""
    head = f"{YOUR_TURN}\n\n{HEADING}\n\n" + "\n".join(actions)
    return head + _problems(stop, len(head) + len(why)) + why


def _problems(stop: Stop, used: int) -> str:
    """The problems, each explained while the comment stays small enough, and then the others by
    their id and title."""
    if not stop.problems:
        return ""
    shown: list[str] = []
    for number, problem in enumerate(stop.problems):
        block = explain(problem, stop.findings_url, stop.way)
        after = stop.problems[number + 1 :]
        # What the names of the problems after this one will need, and the line about them.
        names = sum(len(one_line(other)) + 4 for other in after) + 200
        if shown and used + len(block) + names > MOST_TEXT:
            break
        shown.append(block)
        used += len(block) + 2
    text = "\n\n".join(shown)
    others = stop.problems[len(shown) :]
    if others:
        names = "\n".join(f"- {one_line(other)}" for other in others)
        text += f"\n\n{names}\n\nThe others are in the findings list" + (
            f": {stop.findings_url}." if stop.findings_url else "."
        )
    return f"\n\nProblems to decide:\n\n{text}"
