"""The team's questions to the owner: what one holds, and what is missing from it."""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import cast

# The steps that ask numbered questions.
ASKING_STEPS = ("spec", "plan", "interview")
# The recommended answer is what the owner types, so it stays short.
ANSWER_LENGTH = 40
# What a design to pick between may say about itself.
OPTION_FIELDS = ("name", "get", "adds", "risk", "wrong")
CHOICE_FIELDS = ("answer", "get", "cost")


class QuestionError(ValueError):
    """The questions the team handed over cannot be asked."""

    def __init__(self, message: str, found: tuple["Question", ...] = ()) -> None:
        """Keep what could be read, so that more can be checked in the same go."""
        super().__init__(message)
        self.found = found


@dataclass(frozen=True)
class Question:
    """One question with everything the owner needs to answer it."""

    number: int
    question: str
    recommended: str
    why: str = ""
    problem: str = ""
    example: str = ""
    # The answers to pick between, each with what the owner gets and what it costs.
    choices: tuple[dict[str, str], ...] = ()
    # The designs to pick between, each with its points. A plain question has none.
    options: tuple[dict[str, str], ...] = ()
    # What is always shown under the answers, such as what is left if a problem is accepted.
    note: str = ""
    # Whether the designs are shown as a), b) and so on.
    lettered: bool = True
    answered: bool = False
    # The options of a design question asked before questions kept their parts.
    legacy: str = ""


def new_questions(text: str, *, designs: bool) -> tuple[list[Question], str]:
    """Read the questions the team hands over and the details to show after them, or say
    everything that is wrong with them. Only the plan step may hand over designs."""
    try:
        given: object = json.loads(text)
    except json.JSONDecodeError as error:
        raise QuestionError(f"The questions are not valid JSON: {error}") from None
    details = ""
    if isinstance(given, dict):
        wrapped = cast(dict[str, object], given)
        details = _marks_out(wrapped.get("details"))
        given = wrapped.get("questions")
    if not isinstance(given, list):
        raise QuestionError("The questions must be a list, also when there is only one")
    found: list[Question] = []
    problems: list[str] = []
    for number, item in enumerate(cast(list[object], given), 1):
        fields = cast(dict[str, object], item) if isinstance(item, dict) else {}
        words = {
            name: _one_line(fields.get(name))
            for name in ("question", "recommended", "why", "problem", "example")
        }
        question = Question(
            number,
            words["question"],
            words["recommended"],
            why=words["why"],
            problem=words["problem"],
            example=words["example"],
            choices=_parts(fields.get("choices"), CHOICE_FIELDS),
            options=_parts(fields.get("options"), OPTION_FIELDS),
        )
        options = fields.get("options")
        problems += [f"Question {number}{gap}" for gap in _gaps(question, options)]
        if options and not designs:
            problems.append(f"Question {number} has designs, which only the plan step may ask.")
        found.append(question)
    if problems:
        raise QuestionError("\n".join(problems), tuple(found))
    return found, details


def _gaps(question: Question, options: object) -> list[str]:
    """Everything one question lacks, each as the end of a sentence about it."""
    gaps: list[str] = []
    if not question.question:
        gaps.append(" has no text.")
    if not question.recommended:
        gaps.append(" has no recommended answer.")
    elif "`" in question.recommended or len(question.recommended) > ANSWER_LENGTH:
        gaps.append(
            f" needs a recommended answer of at most {ANSWER_LENGTH} characters and no "
            "backticks, such as yes or b. Put the reason in why."
        )
    if not question.problem:
        gaps.append(" has no problem.")
    if not question.example:
        gaps.append(" has no example.")
    return gaps + (_option_gaps(question, options) if options else _choice_gaps(question))


def _option_gaps(question: Question, options: object) -> list[str]:
    """What is wrong with the designs as they were handed over."""
    given = cast(list[object], options) if isinstance(options, list) else []
    named = [o for o in question.options if o.get("name")]
    if len(given) >= 2 and len(named) == len(given):
        return []
    return [" needs two or more options, each with a name."]


def _choice_gaps(question: Question) -> list[str]:
    """What is missing from the answers to pick between."""
    gaps: list[str] = []
    if len(question.choices) < 2:
        gaps.append(" needs two or more choices.")
    for at, choice in enumerate(question.choices, 1):
        answer = choice.get("answer", "")
        if not answer:
            gaps.append(f", choice {at} has no answer.")
        gaps += [
            f", choice {answer or at} has no {name}."
            for name in ("get", "cost")
            if not choice.get(name)
        ]
    answers = [choice["answer"] for choice in question.choices if choice.get("answer")]
    if len(answers) > 1 and question.recommended and question.recommended not in answers:
        gaps.append(
            f" recommends `{question.recommended}`, which is not one of its answers: "
            f"{', '.join(answers)}."
        )
    return gaps


def _parts(value: object, names: tuple[str, ...]) -> tuple[dict[str, str], ...]:
    """Each choice or design with only the fields it may have, each on one line."""
    given = cast(list[object], value) if isinstance(value, list) else []
    found = [cast(dict[str, object], item) for item in given if isinstance(item, dict)]
    return tuple({name: _one_line(item[name]) for name in names if name in item} for item in found)


def _marks_out(value: object) -> str:
    """The text without marks that would hide it or strike it out."""
    text = value if isinstance(value, str) else ""
    return re.sub(r"<!--|-->|~~", " ", text).strip()


def _one_line(value: object) -> str:
    """The text on one line, without marks that would hide it or strike it out."""
    return " ".join(_marks_out(value).split())


def numbered_from(questions: Iterable[Question], first: int) -> list[Question]:
    """The same questions, numbered on from first."""
    return [replace(question, number=n) for n, question in enumerate(questions, first)]


def example(questions: Iterable[Question]) -> str:
    """An answer to all of these questions that takes each recommendation."""
    return ", ".join(f"{question.number} {question.recommended}" for question in questions)
