"""The team's questions to the owner. Their text on GitHub is the only record of them."""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import cast

from vidhi.core.commands import RUN_NEXT

# The steps that ask numbered questions.
ASKING_STEPS = ("spec", "plan")
# The recommended answer is what the owner types, so it stays short.
ANSWER_LENGTH = 40
# A question and the line under it, as text() writes them.
OPEN = re.compile(r"^(\d+)\. (?!~~)(.+)\n   Recommended: `([^`\n]+)`(?:, (.+))?$", re.MULTILINE)
NUMBERED = re.compile(r"^(\d+)\. ", re.MULTILINE)


class QuestionError(ValueError):
    """The questions the team handed over cannot be asked."""


@dataclass(frozen=True)
class Question:
    """One question with its number, the answer the team recommends and the reason."""

    number: int
    question: str
    recommended: str
    why: str = ""
    # The designs to pick between, each with its four points. A yes or no question has none.
    options: tuple[dict[str, str], ...] = ()

    def text(self) -> str:
        """The question as the owner reads it."""
        why = f", {self.why}" if self.why else ""
        return f"{self.number}. {self.question}\n   Recommended: `{self.recommended}`{why}"


def new_questions(text: str) -> list[Question]:
    """Read the questions the team hands over, or say everything that is wrong with them."""
    try:
        given: object = json.loads(text)
    except json.JSONDecodeError as error:
        raise QuestionError(f"The questions are not valid JSON: {error}") from None
    if not isinstance(given, list):
        raise QuestionError("The questions must be a list, also when there is only one")
    found: list[Question] = []
    problems: list[str] = []
    for number, item in enumerate(cast(list[object], given), 1):
        fields = cast(dict[str, object], item) if isinstance(item, dict) else {}
        words = {name: _one_line(fields.get(name)) for name in ("question", "recommended", "why")}
        question = Question(number, **words, options=_options(fields.get("options")))
        problem = _problem(question) or _option_problem(fields.get("options"))
        if problem:
            problems.append(f"Question {number} {problem}.")
        found.append(question)
    if problems:
        raise QuestionError("\n".join(problems))
    return found


def _option_problem(value: object) -> str:
    """What is wrong with the options as they were handed over, "" when nothing is."""
    if value is None or value == []:
        return ""
    given = cast(list[object], value) if isinstance(value, list) else []
    objects = [cast(dict[str, object], o) for o in given if isinstance(o, dict)]
    named = [o for o in objects if o.get("name")]
    if len(given) >= 2 and len(named) == len(given):
        return ""
    return "needs two or more options, each with a name"


def _options(value: object) -> tuple[dict[str, str], ...]:
    """Each option with its words on one line."""
    given = cast(list[object], value) if isinstance(value, list) else []
    found = [cast(dict[str, object], item) for item in given if isinstance(item, dict)]
    return tuple({str(key): _one_line(words) for key, words in item.items()} for item in found)


def _one_line(value: object) -> str:
    """The text on one line, without marks that would hide it or strike it out."""
    text = value if isinstance(value, str) else ""
    return " ".join(re.sub(r"<!--|-->|~~", " ", text).split())


def _problem(question: Question) -> str:
    """What is wrong with a question, or ""."""
    if not question.question:
        return "has no text"
    if not question.recommended:
        return "has no recommended answer"
    if "`" in question.recommended or len(question.recommended) > ANSWER_LENGTH:
        return (
            f"needs a recommended answer of at most {ANSWER_LENGTH} characters and no backticks, "
            "such as yes or b. Put the reason in why"
        )
    return ""


def open_questions(bodies: Iterable[str]) -> list[Question]:
    """The questions in these comments that are not struck out, by number."""
    found: dict[int, Question] = {}
    closed: set[int] = set()
    for body in bodies:
        text = _plain_lines(body)
        shown = {
            int(number): Question(int(number), question, recommended, why)
            for number, question, recommended, why in OPEN.findall(text)
        }
        found.update(shown)
        closed |= {int(number) for number in NUMBERED.findall(text)} - shown.keys()
    return [found[number] for number in sorted(found) if number not in closed]


def next_number(bodies: Iterable[str]) -> int:
    """The first number that no question in these comments ever had."""
    used = [int(number) for body in bodies for number in NUMBERED.findall(_plain_lines(body))]
    return max(used, default=0) + 1


def numbered_from(questions: Iterable[Question], first: int) -> list[Question]:
    """The same questions, numbered on from first."""
    return [replace(question, number=n) for n, question in enumerate(questions, first)]


def strike_out(body: str, numbers: Iterable[int]) -> str:
    """The comment with these questions struck out."""
    wanted = set(numbers)

    def struck(match: re.Match[str]) -> str:
        """One question with a line through it, or as it was."""
        if int(match.group(1)) not in wanted:
            return match.group(0)
        asked, recommended = match.group(0).split("\n")
        number, question = asked.split(" ", 1)
        return f"{number} ~~{question}~~\n   ~~{recommended.strip()}~~"

    return OPEN.sub(struck, _plain_lines(body))


def example(questions: Iterable[Question]) -> str:
    """An answer to all of these questions that takes each recommendation."""
    return ", ".join(f"{question.number} {question.recommended}" for question in questions)


def comment(questions: list[Question], *, new: int, step: str, project: str) -> str:
    """The comment that asks these questions, new of them for the first time."""
    count = f"<!-- harness-questions v1 project={project} step={step} count={new} -->"
    if not questions:
        return count
    asked = "\n".join(question.text() for question in questions)
    return (
        f"The team has questions for you.\n\n{asked}\n\n"
        f"Example: `{RUN_NEXT.word}` {example(questions)}\n\n{count}"
    )


def _plain_lines(body: str) -> str:
    """The text with the line ends a browser adds taken out."""
    return body.replace("\r\n", "\n")
