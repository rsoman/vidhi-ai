"""Reads a spec's proof table and names each criterion it does not prove."""

import re
from dataclasses import dataclass

from vidhi.core.spec_check import Problem, criteria_entries

PROOF_HEADING = re.compile(r"^##\s+Proof\s*$", re.IGNORECASE)
SECTION_END = re.compile(r"^##?\s")
# A bar between two cells. One written as \| is part of the text.
BAR = re.compile(r"(?<!\\)\|")
CRITERION_ID = re.compile(r"\bAC(\d+)\b")
# The criterion, how to cause the case and what is seen.
COLUMNS = 3
# What the template has where text belongs.
PLACEHOLDER = "..."


@dataclass(frozen=True)
class _Row:
    """One row of the table: its line, the criterion it is for and whether every cell is filled."""

    line: int
    number: int
    complete: bool


def has_table(text: str) -> bool:
    """Whether the spec has a proof table section."""
    return any(PROOF_HEADING.match(line) for line in text.splitlines())


def proof_problems(text: str) -> list[Problem]:
    """What is wrong with the spec's proof table, in line order."""
    lines = text.splitlines()
    criteria, _ = criteria_entries(lines)
    rows = _rows(lines)
    proven = {row.number for row in rows}
    known = {entry.number for entry in criteria}
    problems = [
        _problem(
            entry.line,
            entry.number,
            f"AC{entry.number} has no row in the proof table.",
            "Add one under `## Proof`: how to cause the case, and what is then seen.",
        )
        for entry in criteria
        if entry.number not in proven
    ]
    for row in rows:
        if row.number not in known:
            what = f"The proof table has a row for AC{row.number}, which is not in the spec."
            problems.append(_problem(row.line, row.number, what, "Remove the row or correct it."))
        elif not row.complete:
            what = f"The row for AC{row.number} has an empty cell."
            fix = "Say how to cause the case and what is then seen."
            problems.append(_problem(row.line, row.number, what, fix))
    return sorted(problems, key=lambda problem: problem.line)


def _problem(line: int, number: int, what: str, fix: str) -> Problem:
    """A problem with the proof of one criterion."""
    return Problem(line, "proof", f"AC{number}", what, fix)


def _rows(lines: list[str]) -> list[_Row]:
    """The rows of the proof table that name a criterion."""
    rows: list[_Row] = []
    inside = False
    for line_number, line in enumerate(lines, start=1):
        if SECTION_END.match(line):
            inside = bool(PROOF_HEADING.match(line))
        elif inside and line.lstrip().startswith("|"):
            cells = [cell.strip() for cell in BAR.split(line.strip().strip("|"))]
            complete = len(cells) >= COLUMNS and all(
                cell not in ("", PLACEHOLDER) for cell in cells[:COLUMNS]
            )
            ids = CRITERION_ID.findall(cells[0])
            rows += [_Row(line_number, int(number), complete) for number in ids]
    return rows
