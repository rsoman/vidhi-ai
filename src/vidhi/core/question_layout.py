"""Writes the comment the owner reads: where the ticket stands, each question and how to answer."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace

from vidhi.core.commands import RUN_NEXT
from vidhi.core.parts import POINTS, line
from vidhi.core.question_record import OLD_QUESTION, RECORD, asked_in, plain_lines, record
from vidhi.core.questions import Question, example

LETTERS = "abcdefghij"
# What happens once the owner has answered, for each step that asks.
NEXT = {
    "spec": "the team writes the spec and asks you to approve it",
    "plan": "the team finishes the plan, has it challenged and asks you to approve it",
    "interview": (
        "the team shows you the decisions and the issue text, and changes nothing until you "
        "comment `/create`"
    ),
}


@dataclass(frozen=True)
class Post:
    """What surrounds the questions of one comment."""

    step: str
    project: str
    # The ticket's title in quotes, or its number.
    ticket: str
    new: int = 0
    details: str = ""
    # The last line, in place of the example answer.
    closing: str = ""


def ticket_name(title: str, number: int) -> str:
    """How the ticket is named at the top of a comment."""
    shown = line(title)
    return f'"{shown}"' if shown else f"#{number}"


def count_marker(project: str, step: str, new: int) -> str:
    """The hidden line that counts the questions asked for the first time."""
    return f"<!-- harness-questions v1 project={project} step={step} count={new} -->"


def comment(questions: list[Question], post: Post) -> str:
    """The comment that asks these questions. With none it only records the count."""
    count = count_marker(post.project, post.step, post.new)
    if not questions:
        return count
    answers = "answer" if len(questions) == 1 else "answers"
    parts = [
        f"{len(questions)} {answers} needed. The line at the end takes every recommendation.",
        f"**Where we are:** {post.ticket}. After your answers {NEXT[post.step]}.",
        *(section(question) for question in questions),
        *([post.details] if post.details else []),
        post.closing or _example_line(questions, post.step),
    ]
    return "\n\n".join(parts) + f"\n\n{count}\n{record(post.project, questions)}"


def section(question: Question) -> str:
    """One question as the owner reads it. An answered one is struck out."""
    if question.answered:
        return f"### ~~{question.number}. {question.question}~~\nAnswered."
    why = f", {question.why}" if question.why else ""
    lines = [
        f"### {question.number}. {question.question}",
        f"Recommended: `{question.recommended}`{why}",
    ]
    told = [("The problem", question.problem), ("For example", question.example)]
    said = [f"**{label}:** {words}" for label, words in told if words]
    if said:
        lines += ["", *said]
    if question.choices:
        lines += ["", *(_choice_line(choice) for choice in question.choices)]
    for at, option in enumerate(question.options):
        lines += ["", *_option_lines(option, LETTERS[at] if question.lettered else "")]
    if question.note:
        lines += ["", question.note]
    if question.legacy:
        lines += ["", question.legacy]
    return "\n".join(lines)


def strike_out(body: str, numbers: Iterable[int]) -> str:
    """The comment with these questions struck out."""
    wanted = set(numbers)
    text = plain_lines(body)
    kept = asked_in(text)
    if kept is None:
        return _strike_old(text, wanted)
    after = [replace(q, answered=q.answered or q.number in wanted) for q in kept]
    if after == list(kept):
        return text
    for before, now in zip(kept, after, strict=True):
        if before != now:
            text = _struck(text, before, now)
    last = list(RECORD.finditer(text))[-1]
    return text[: last.start()] + record(last[1], after) + text[last.end() :]


def _struck(text: str, before: Question, now: Question) -> str:
    """The text with one question struck out. One that was edited by hand has only its heading
    struck."""
    if section(before) in text:
        return text.replace(section(before), section(now))
    heading = re.compile(rf"^### {before.number}\. .*$", re.MULTILINE)
    return heading.sub(lambda _: section(now).split("\n")[0], text)


def _strike_old(text: str, wanted: set[int]) -> str:
    """An older comment with these questions struck out."""

    def struck(match: re.Match[str]) -> str:
        """One question with a line through it, or as it was."""
        if int(match.group(1)) not in wanted:
            return match.group(0)
        asked, recommended = match.group(0).split("\n")
        number, question = asked.split(" ", 1)
        return f"{number} ~~{question}~~\n   ~~{recommended.strip()}~~"

    return OLD_QUESTION.sub(struck, text)


def _example_line(questions: list[Question], step: str) -> str:
    """The last line: an answer that takes each recommendation."""
    if step == "interview":
        return f"Example: {example(questions)}"
    return f"Example: `{RUN_NEXT.word}` {example(questions)}"


def _choice_line(choice: dict[str, str]) -> str:
    """One answer to pick, with what the owner gets and what it costs."""
    get, cost = _sentence(choice.get("get", "")), _sentence(choice.get("cost", ""))
    return f"- `{choice.get('answer', '')}`. You get: {get} It costs: {cost}"


def _option_lines(option: dict[str, str], letter: str) -> list[str]:
    """One design with its points, and what the lead engineer said of it."""
    heading = f"{letter}) {option.get('name', '')}" if letter else option.get("name", "")
    lines = [f"**{heading}**".replace(" **", "**")]
    lines += [f"- {title}: {option.get(key, '')}" for key, (title, _) in POINTS.items()]
    if "view" in option:
        lines.append(f"- The lead engineer: {option['view']}")
    return lines


def _sentence(words: str) -> str:
    """The words ending in a full stop."""
    return words if words.endswith((".", "?", "!")) else f"{words}."
