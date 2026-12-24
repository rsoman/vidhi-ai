"""What every issue the team writes looks like, so someone new to it can read it."""

import re
from collections.abc import Mapping

from vidhi.core.named_parts import part_problems, read_parts, text_before_parts

NOTES = "Technical notes"
# The lists an interview keeps. They may be left out and do not count towards the word limit.
DECISION_LISTS = ("Decisions from the interview", "Open decisions and assumptions")
# Every part, in the order an issue has them.
PARTS = (
    "In short",
    "What happens today",
    "Why it matters",
    "What should happen",
    "Done when",
    "Not included",
    *DECISION_LISTS,
    NOTES,
)
OPTIONAL = frozenset({"Not included", *DECISION_LISTS})
# The most words before the technical notes, so an issue reads on one screen.
MOST_WORDS = 300
# The level of a part's heading. Smaller headings are part of the text.
LEVELS = (2,)
# A list's dash or number, which is not a word.
LIST_MARK = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s", re.MULTILINE)
# What a part says when nobody wrote it.
NOT_WRITTEN = "Not written"


def shape_problems(body: str) -> list[str]:
    """Everything that stops this text from being an issue a new reader can follow."""
    parts = read_parts(body, levels=LEVELS)
    # Whatever follows the technical notes belongs to them.
    end = next((i for i, part in enumerate(parts) if part.name == NOTES), len(parts))
    parts = parts[: end + 1]
    problems = part_problems(parts, order=PARTS, optional=OPTIONAL)
    if text_before_parts(body, levels=LEVELS):
        problems.append(f'there is text before "{PARTS[0]}"')
    words = sum(
        len(LIST_MARK.sub("", part.text).split())
        for part in parts
        if part.name not in (NOTES, *DECISION_LISTS)
    )
    if words > MOST_WORDS:
        problems.append(f'{words} words before "{NOTES}", at most {MOST_WORDS}')
    return problems


def write_body(words: Mapping[str, str], notes: str) -> str:
    """An issue with every part, from the text given under each part's name and the notes."""
    names = [name for name in PARTS if name not in (NOTES, *DECISION_LISTS)]
    parts = [f"## {name}\n\n{words.get(name) or NOT_WRITTEN}" for name in names]
    return "\n\n".join([*parts, f"## {NOTES}\n\n{notes}"])
