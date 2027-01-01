"""The hidden line that keeps each question's parts, and reading questions back from comments."""

import base64
import json
import re
import zlib
from collections.abc import Iterable
from dataclasses import asdict, replace
from typing import Any, cast

from vidhi.core.questions import Question

RECORD = re.compile(r"<!-- harness-asked v1 project=(\S+) data=([A-Za-z0-9_=-]+) -->")
# Older comments: a question and the line under it.
OLD_QUESTION = re.compile(
    r"^(\d+)\. (?!~~)(.+)\n   Recommended: `([^`\n]+)`(?:, (.+))?$", re.MULTILINE
)
OLD_NUMBER = re.compile(r"^(\d+)\. ", re.MULTILINE)
# The options written under an older design question.
OLD_OPTIONS = re.compile(r"(?:\n\n\*\*[a-j]\).*(?:\n- .*)+)+")


def pack(questions: Iterable[Question]) -> str:
    """The questions as text that fits in a hidden line."""
    return base64.urlsafe_b64encode(_data(questions)).decode()


def _data(questions: Iterable[Question]) -> bytes:
    """The questions written out, in any language's own letters."""
    return json.dumps([asdict(q) for q in questions], ensure_ascii=False).encode()


def unpack(data: str) -> tuple[Question, ...]:
    """The questions held in a hidden line."""
    raw = base64.urlsafe_b64decode(data)
    # A line that was not made smaller starts with the list itself.
    text = raw if raw.startswith(b"[") else zlib.decompress(raw)
    items = cast(list[dict[str, Any]], json.loads(text))
    return tuple(_question(item) for item in items)


def _question(item: dict[str, Any]) -> Question:
    """One question from its record, where a list stands for each group of parts."""
    parts = {name: tuple(item.get(name, ())) for name in ("choices", "options")}
    return replace(Question(**item), **parts)


def record(project: str, questions: Iterable[Question]) -> str:
    """The hidden line for the questions shown in one comment."""
    # Made smaller, because it sits in the same comment as the text the owner reads.
    data = base64.urlsafe_b64encode(zlib.compress(_data(questions))).decode()
    return f"<!-- harness-asked v1 project={project} data={data} -->"


def asked_in(body: str) -> tuple[Question, ...] | None:
    """The questions a comment records, or None for a comment that records none."""
    lines = list(RECORD.finditer(body))
    # The team's own line is the last one; anything above it is only text.
    return unpack(lines[-1][2]) if lines else None


def open_questions(bodies: Iterable[str]) -> list[Question]:
    """The questions in these comments that are not answered, by number."""
    found: dict[int, Question] = {}
    closed: set[int] = set()
    for body in bodies:
        text = plain_lines(body)
        kept = asked_in(text)
        shown = _old_questions(text) if kept is None else {q.number: q for q in kept}
        numbers = _old_numbers(text) if kept is None else set(shown)
        found.update({n: q for n, q in shown.items() if not q.answered})
        closed |= {n for n in numbers if n not in shown or shown[n].answered}
    return [found[number] for number in sorted(found) if number not in closed]


def next_number(bodies: Iterable[str]) -> int:
    """The first number that no question in these comments ever had."""
    used: set[int] = set()
    for body in bodies:
        text = plain_lines(body)
        kept = asked_in(text)
        used |= _old_numbers(text) if kept is None else {q.number for q in kept}
    return max(used, default=0) + 1


def plain_lines(body: str) -> str:
    """The text with the line ends a browser adds taken out."""
    return body.replace("\r\n", "\n")


def _old_numbers(text: str) -> set[int]:
    """The numbers of all the questions in an older comment, answered or not."""
    return {int(number) for number in OLD_NUMBER.findall(text)}


def _old_questions(text: str) -> dict[int, Question]:
    """The open questions of an older comment, with the options shown under each."""
    found: dict[int, Question] = {}
    for match in OLD_QUESTION.finditer(text):
        number, question, recommended, why = match.groups()
        options = OLD_OPTIONS.match(text, match.end())
        found[int(number)] = Question(
            int(number),
            question,
            recommended,
            why or "",
            legacy=options[0].strip() if options else "",
        )
    return found
