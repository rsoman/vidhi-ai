"""Parts of a plan that keep going wrong: what the lead engineer says about a finding, the
question the owner gets on a second problem, and the answers to it.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, cast

from vidhi.core.commands import REVISE_PLAN, RUN_NEXT, is_command
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.questions import Question
from vidhi.core.run_record import read_run_records

ASKED_KIND, ANSWER_KIND, HOLD_KIND = "part", "part-answer", "part-hold"
OPTIONS = ("redesign", "drop", "accept")
# The answer that has the other findings fixed while the question stays open.
OTHERS = "others"
# What the owner is told about each option, in this order.
POINTS = {
    "get": ("What you get", "what you get"),
    "adds": ("What it adds", "what it adds"),
    "risk": ("What can go wrong", "what can go wrong"),
    "wrong": ("When the recommendation would be wrong", "when the recommendation would be wrong"),
}
OPTION = r"(?:redesign|drop|accept|others first)"
WORDS = re.compile(rf"\b({OPTION})\b")
# An answer is only options, with commas, "and" or "or" between them.
PLAIN = re.compile(rf"{OPTION}(?:(?:\s*(?:,|/)\s*|\s+(?:(?:and|or)\s+)?){OPTION})*")
BARE = re.compile(rf"{OPTION}\b")


class PartError(ValueError):
    """What the lead engineer said about a part cannot be read."""


@dataclass(frozen=True)
class PartCall:
    """What the lead engineer says about the part a finding is in, and what the owner chose."""

    part: str
    second_of: str = ""
    choice: dict[str, Any] = field(default_factory=dict[str, Any])
    chosen: str = ""


def read_part_call(data: object) -> PartCall:
    """Build the value from JSON."""
    if not isinstance(data, dict):
        raise PartError("part_call must be an object")
    given = cast(dict[str, Any], data)
    unknown = set(given) - {"part", "second_of", "choice", "chosen"}
    part, second_of = given.get("part"), given.get("second_of", "")
    choice: object = given.get("choice") or {}
    chosen = given.get("chosen", "")
    if unknown or not isinstance(part, str) or not part.strip():
        raise PartError("part_call needs the part in a few words")
    if not (isinstance(second_of, str) and isinstance(chosen, str) and isinstance(choice, dict)):
        raise PartError("part_call has a value of the wrong type")
    return PartCall(" ".join(part.split()), second_of, cast(dict[str, Any], choice), chosen)


def line(value: object) -> str:
    """The text on one line, with nothing that could hide or strike out what is around it."""
    text = value if isinstance(value, str) else ""
    return " ".join(re.sub(r"<!--|-->|~~|`", " ", text).split())


def choice_problems(finding_id: str, choice: dict[str, Any], *, security: bool) -> list[str]:
    """What is missing from the options the owner would be shown."""
    offered = [name for name in OPTIONS if name != "accept" or not security]
    problems: list[str] = []
    for name in offered:
        given = cast(dict[str, Any], choice.get(name) or {})
        problems += [
            f"Option {name} of {finding_id} does not say {asked}."
            for key, (_, asked) in POINTS.items()
            if not line(given.get(key))
        ]
    if security and choice.get("accept"):
        problems.append(f"{finding_id} is about security, so accept may not be offered.")
    if choice.get("recommended") not in offered:
        problems.append(f"The question on {finding_id} does not recommend an option.")
    return problems


@dataclass(frozen=True)
class Problem:
    """A finding in plain words, and an example of it."""

    words: str = ""
    example: str = ""


def part_question(
    number: int, finding_id: str, call: PartCall, *, security: bool, problems: dict[str, Problem]
) -> tuple[Question, str]:
    """The question about a second problem, and how to answer it."""
    choice = call.choice
    offered = [name for name in OPTIONS if name != "accept" or not security]
    best = choice.get("recommended") if choice.get("recommended") in offered else offered[0]
    part = line(call.part)
    named = " ".join(f"{i}: {line(words.words)}" for i, words in problems.items())
    seen = problems.get(finding_id, Problem())
    options = tuple(
        {"name": name}
        | {key: line(cast(dict[str, Any], choice.get(name) or {}).get(key)) for key in POINTS}
        for name in offered
    )
    harm = (
        f"If you accept, this is left as it is: {line(choice.get('harm'))}"
        if "accept" in offered
        else ""
    )
    others = (
        f"`{RUN_NEXT.word} {number} others first` has the other findings fixed first and leaves "
        "this question open."
    )
    question = Question(
        number,
        f'{finding_id}: {", ".join(offered[:-1])} or {offered[-1]} the part "{call.part}"?',
        str(best),
        line(choice.get("why")) or "see below",
        problem=f"{finding_id} is a second problem in {part}, after {call.second_of}. {named}",
        example=line(seen.example or seen.words),
        options=options,
        lettered=False,
        note="\n\n".join(part for part in (harm, others) if part),
    )
    return question, f"Answer with `{RUN_NEXT.word} {number} {best}`."


def answers_in(body: str, number: int) -> list[str] | None:
    """The options a command gives for this question, or None when it is not about it. Words
    around an option give none, so that "do not drop" is never read as "drop"."""
    if not any(is_command(body, command.word) for command in (RUN_NEXT, REVISE_PLAN)):
        return None
    first, *below = body.strip().split("\n")
    words = first.split(maxsplit=1)
    on_line = words[1] if len(words) > 1 else ""
    # "drop" with no number says what the owner wants but not for which question.
    if BARE.match(on_line.strip().lower()):
        return []
    # A line below answers when it starts with a number and names an option.
    lines = [line.strip() for line in below]
    answers = [on_line, *(x for x in lines if x[:1].isdigit() and WORDS.search(x.lower()))]
    for text in answers:
        found = re.search(
            rf"(?<![\w-]){number}(?![\w-])[.):]?(.*?)(?=(?<![\w-])\d+(?![\w-])|$)", text
        )
        if found:
            said = found.group(1).strip(" .,;:!").lower()
            return list(dict.fromkeys(WORDS.findall(said))) if PLAIN.fullmatch(said) else []
    return None


def answer_marker(project: str, comment: int, number: int, finding_id: str, option: str) -> str:
    """The hidden line that says an owner's comment was read, so it is never read again."""
    return (
        f"<!-- harness-{ANSWER_KIND} v1 project={project} comment={comment} question={number} "
        f"finding={finding_id} option={option} -->"
    )


@dataclass(frozen=True)
class Asked:
    """A part question on the PR, and where it was asked."""

    number: int
    finding_id: str
    comment: Comment


def asked_questions(
    comments: Iterable[Comment], *, project: str, trusted: frozenset[str]
) -> dict[str, Asked]:
    """Each finding's part question, the first time it was asked."""
    found: dict[str, Asked] = {}
    for comment in comments:
        if comment.author not in trusted:
            continue
        for marker in read_markers(comment.body, kind=ASKED_KIND, project=project):
            finding_id = str(marker.fields["finding"])
            number = int(marker.fields["question"])
            found.setdefault(finding_id, Asked(number, finding_id, comment))
    return found


@dataclass(frozen=True)
class Choices:
    """What the owner's answers on this PR still ask of the team, read from its comments."""

    # The owner chose, and no plan run has finished since.
    due: bool = False
    # A drop is waiting for its plan run, which may change specs and product pages.
    dropping: bool = False
    # Spec and plan approvals up to these comments no longer count.
    spec_lapse: int = 0
    plan_lapse: int = 0
    # How many questions were answered; each allows one more challenge.
    answered: int = 0


def choices(comments: list[Comment], *, project: str, trusted: frozenset[str]) -> Choices:
    """Read the answers, without those taken back, and what has run since each."""
    ours = [c for c in comments if c.author in trusted]
    standing: dict[int, tuple[int, str]] = {}
    for comment in ours:
        for marker in read_markers(comment.body, kind=ANSWER_KIND, project=project):
            option = str(marker.fields["option"])
            if option in (*OPTIONS, OTHERS):
                standing[int(marker.fields["question"])] = (comment.id, option)
        for marker in read_markers(comment.body, kind=HOLD_KIND, project=project):
            standing.pop(int(marker.fields["question"]), None)
    runs = [
        c.id
        for c in ours
        for r in read_run_records([c], project=project, trusted=trusted)
        if r.fields["step"] == "plan" and r.fields["outcome"] == "ok"
    ]
    # A run that stopped to ask has read the answers, though a drop still waits for its plan.
    read = [
        c.id
        for c in ours
        for r in read_run_records([c], project=project, trusted=trusted)
        if r.fields["step"] == "plan" and r.fields["outcome"] in ("ok", "asked")
    ]
    due = dropping = False
    lapse = plan_lapse = 0
    for said, option in standing.values():
        done = next((run for run in runs if run > said), None)
        due = due or not any(run > said for run in read)
        if option != OTHERS:
            plan_lapse = max(plan_lapse, done or comments[-1].id)
        if option == "drop":
            dropping = dropping or done is None
            lapse = max(lapse, done or comments[-1].id)
    return Choices(due, dropping, lapse, plan_lapse, len(standing))
