"""The parts a plan and a walkthrough need, so a reader can follow the design behind them."""

import re

from vidhi.core.named_parts import Part, part_problems, read_parts

# The parts a plan opens with, in order. A small change may give only three of them.
PLAN_OPENING = (
    "The problem",
    "How it works",
    "Approaches",
    "The choice",
    "Design",
    "What could break it",
)
SMALL_PLAN_OPENING = ("The problem", "How it works", "The choice")
WALKTHROUGH_PARTS = (
    "What you can do now",
    "How it works",
    "Decisions and trade-offs",
    "What could break it",
    "Tests",
    "Asks for you",
    "Where to look",
)
# The most files a walkthrough points the owner to.
MOST_FILES = 10
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")
# The notes the harness reads, which a reader of the page does not see.
HIDDEN = re.compile(r"<!--.*?-->", re.DOTALL)


def plan_problems(text: str, *, small: bool) -> list[str]:
    """What is wrong with the opening of a plan."""
    needed = SMALL_PLAN_OPENING if small else PLAN_OPENING
    parts = _parts(text)
    opening = [part for part in parts if part.name in needed]
    problems = part_problems(opening, order=needed)
    return problems + _early_parts(parts, needed)


def walkthrough_problems(text: str) -> list[str]:
    """What is wrong with a walkthrough."""
    parts = [part for part in _parts(text) if part.name in WALKTHROUGH_PARTS]
    problems = part_problems(parts, order=WALKTHROUGH_PARTS)
    files = _files_named(parts)
    if files > MOST_FILES:
        problems.append(f'"Where to look" names {files} files, at most {MOST_FILES}')
    return problems


def _parts(text: str) -> list[Part]:
    """The parts a reader sees."""
    return read_parts(HIDDEN.sub("", text), levels=(2,))


def _early_parts(parts: list[Part], needed: tuple[str, ...]) -> list[str]:
    """Each other section that comes before the opening is over."""
    last = max((n for n, part in enumerate(parts) if part.name in needed), default=0)
    return [
        f'"{part.name}" comes before the opening parts'
        for part in parts[:last]
        if part.name not in PLAN_OPENING
    ]


def _files_named(parts: list[Part]) -> int:
    """How many files "Where to look" lists, one to a line."""
    where = next((part.text for part in parts if part.name == "Where to look"), "")
    lines = where.splitlines()
    listed = [line for line in lines if LIST_ITEM.match(line)]
    return len(listed or [line for line in lines if line.strip()])
