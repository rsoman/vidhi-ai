"""Works out which product page rows a finished PR turns into built."""

import re
from dataclasses import dataclass, field

from vidhi.core.page_criteria import ID, SPEC_AC

# A bar between two cells. One written as \| is part of the text.
BAR = re.compile(r"(?<!\\)\|")
ISSUE = re.compile(r"#(\d+)")


@dataclass(frozen=True)
class PageStatus:
    """The pages to change with their new text, the rows that changed, and what to tell the owner
    about the rows that did not."""

    pages: dict[str, str] = field(default_factory=dict[str, str])
    changed: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Row:
    """One table row: where it is, its id, the specs its source names and its status."""

    page: str
    line: int
    id: str
    specs: frozenset[str]
    status: str


def mark_built(pages: dict[str, str], *, specs: list[str], bugs: tuple[int, ...]) -> PageStatus:
    """The pages with the rows of these specs, and of these bug issues, marked as built."""
    rows = [row for page in sorted(pages) for row in _rows(page, pages[page])]
    ours = frozenset(specs)
    fixed = frozenset(str(bug) for bug in bugs)
    built = _built_specs(rows)
    changed: list[_Row] = []
    notes = [
        f"No product page names spec {spec}. Ask the product owner to add its rows, or merge "
        "without them."
        for spec in specs
        if not any(spec in row.specs for row in rows)
    ]
    for row in rows:
        if row.status == "planned" and row.specs & ours:
            unfinished = sorted(row.specs - ours - built)
            if unfinished:
                notes.append(_waits_for_specs(row, unfinished))
            else:
                changed.append(row)
        elif row.status.startswith("not yet working"):
            issues = set(ISSUE.findall(row.status))
            if issues and issues <= fixed:
                changed.append(row)
            elif issues & fixed:
                notes.append(_waits_for_bugs(row, issues - fixed))
    return PageStatus(_with_built(pages, changed), tuple(row.id for row in changed), tuple(notes))


def _rows(page: str, text: str) -> list[_Row]:
    """The table rows of a page that have an id, a source and a status."""
    rows: list[_Row] = []
    for number, line in enumerate(text.splitlines()):
        cells = [cell.strip() for cell in BAR.split(line.strip())]
        # The bars at both ends leave an empty cell on each side of the four real ones.
        if len(cells) == 6 and ID.match(cells[1]):
            named = frozenset(spec for spec, _ in SPEC_AC.findall(cells[3]))
            rows.append(_Row(page, number, cells[1], named, _without_links(cells[4]).lower()))
    return rows


def _without_links(status: str) -> str:
    """The words of a status, with only the text of each link."""
    return re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", status)


def _built_specs(rows: list[_Row]) -> frozenset[str]:
    """The specs with a built row of their own and no row of their own still planned."""
    own = [row for row in rows if len(row.specs) == 1]
    built = {spec for row in own if row.status.startswith("built") for spec in row.specs}
    planned = {spec for row in own if row.status == "planned" for spec in row.specs}
    return frozenset(built - planned)


def _with_built(pages: dict[str, str], changed: list[_Row]) -> dict[str, str]:
    """The text of each page that changes, where only the status cell of these rows differs."""
    result: dict[str, str] = {}
    for page in {row.page for row in changed}:
        lines = pages[page].splitlines(keepends=True)
        for row in changed:
            if row.page == page:
                bars = [found.start() for found in BAR.finditer(lines[row.line])]
                before, after = lines[row.line][: bars[-2] + 1], lines[row.line][bars[-1] :]
                lines[row.line] = f"{before} built {after}"
        result[page] = "".join(lines)
    return result


def _waits_for_specs(row: _Row, specs: list[str]) -> str:
    """Why a row stays planned when it also names other specs."""
    names = " and ".join(f"spec {spec}" for spec in specs)
    return (
        f"{row.id} stays planned: it also names {names}, and no product page shows that as built. "
        "Merge without it, or change the row by hand."
    )


def _waits_for_bugs(row: _Row, issues: set[str]) -> str:
    """Why a row stays not yet working when it also names other bugs."""
    names = ", ".join(f"#{issue}" for issue in sorted(issues, key=int))
    return (
        f"{row.id} stays not yet working: it also names {names}. Merge without it, or change the "
        "row by hand."
    )
