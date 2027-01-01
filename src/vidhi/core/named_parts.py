"""Reads the headed parts of a Markdown text and says what is wrong with them."""

import re
from dataclasses import dataclass

# The line that opens or closes a block of code.
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
# A heading, with or without closing hashes.
HEADING = re.compile(r"^(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")


@dataclass(frozen=True)
class Part:
    """One heading and the text under it."""

    name: str
    text: str
    # How many hash marks head it.
    level: int = 2


def read_parts(text: str, *, levels: tuple[int, ...]) -> list[Part]:
    """The parts headed at these levels, in order. Code blocks and quotes hold no headings."""
    found = _split(text, levels)[1]
    return [Part(name, "\n".join(lines).strip(), level) for name, level, lines in found]


def text_before_parts(text: str, *, levels: tuple[int, ...]) -> str:
    """What the reader sees before the first part, hidden comments left out."""
    intro = "\n".join(_split(text, levels)[0])
    return re.sub(r"<!--.*?-->", "", intro, flags=re.DOTALL).strip()


def _split(
    text: str, levels: tuple[int, ...]
) -> tuple[list[str], list[tuple[str, int, list[str]]]]:
    """The lines before the first part, then each part's name, level and lines."""
    intro: list[str] = []
    parts: list[tuple[str, int, list[str]]] = []
    fence = ""
    for line in text.splitlines():
        heading = None
        found = FENCE.match(line)
        if fence:
            # Only the same mark, at least as long, ends a block of code.
            if found and found.group(1).startswith(fence):
                fence = ""
        elif found:
            fence = found.group(1)
        else:
            heading = HEADING.match(line)
        if heading and len(heading.group(1)) in levels:
            parts.append((heading.group(2), len(heading.group(1)), []))
        else:
            (parts[-1][2] if parts else intro).append(line)
    return intro, parts


def part_problems(
    parts: list[Part], *, order: tuple[str, ...], optional: frozenset[str] = frozenset()
) -> list[str]:
    """Each needed part that is missing or empty, and each that is extra or out of place.

    order lists every part allowed, in the order they must come.
    """
    found = {part.name: part.text for part in parts}
    problems: list[str] = []
    for name in order:
        if name not in found:
            if name not in optional:
                problems.append(f'"{name}" is missing')
        elif not found[name]:
            problems.append(f'"{name}" is empty')
    last = -1
    for part in parts:
        if part.name not in order:
            problems.append(f'"{part.name}" is not a part of an issue')
        elif order.index(part.name) < last:
            problems.append(f'"{part.name}" is out of order')
        else:
            last = order.index(part.name)
    return problems
