"""Reads the headed parts of a Markdown text and says what is wrong with them."""

import re
from dataclasses import dataclass

# The line that opens or closes a block of code.
FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")


@dataclass(frozen=True)
class Part:
    """One heading and the text under it."""

    name: str
    text: str


def read_parts(text: str, *, levels: tuple[int, ...]) -> list[Part]:
    """The parts headed at these levels, in order. Code blocks and quotes hold no headings."""
    parts: list[tuple[str, list[str]]] = []
    in_code = False
    for line in text.splitlines():
        if FENCE.match(line):
            in_code = not in_code
        heading = None if in_code else HEADING.match(line)
        if heading and len(heading.group(1)) in levels:
            parts.append((heading.group(2), []))
        elif parts:
            parts[-1][1].append(line)
    return [Part(name, "\n".join(lines).strip()) for name, lines in parts]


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
