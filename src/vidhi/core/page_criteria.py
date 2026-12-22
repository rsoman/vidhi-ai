"""Reads the numbered rows of a product page's table, and says which of them a bug can break."""

import re
from dataclasses import dataclass

# A row's first cell: the page's word, a dash and a number.
ID = re.compile(r"^([A-Z][A-Z0-9]*)-(\d+)$")
# The Source cell text that marks behaviour the code had before it had specs.
EXISTING = "existing behaviour"
# A spec criterion named in a Source cell: "spec 004 AC3", or "AC1 to AC2" after the spec number.
SPEC_AC = re.compile(r"spec (\d+) (AC\d+(?: to AC\d+)?)", re.IGNORECASE)
# A bug issue linked in a status, as "#12".
BUG_ISSUE = re.compile(r"#\d+")


@dataclass(frozen=True)
class PageCriterion:
    """One row of the table. existing is True for behaviour that was there before the project had
    specs.
    """

    id: str
    text: str
    source: str
    status: str
    page: str

    @property
    def existing(self) -> bool:
        """Whether the Source cell starts with the existing-behaviour mark."""
        return self.source.lower().startswith(EXISTING)


def read_page_criteria(text: str, page: str) -> list[PageCriterion]:
    """The criteria of one page, in page order; a row whose first cell is not an id is skipped."""
    criteria: list[PageCriterion] = []
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if line.strip().startswith("|") and len(cells) >= 4 and ID.match(cells[0]):
            criteria.append(PageCriterion(cells[0], cells[1], cells[2], cells[3], page))
    return criteria


def find_criterion(criteria: list[PageCriterion], criterion_id: str) -> PageCriterion | None:
    """The criterion with this id, or None when no page has it."""
    return next((item for item in criteria if item.id == criterion_id), None)


def counts_for_bug(criterion: PageCriterion) -> bool:
    """Whether a bug can break this row: it is built, or known not to work and linked to a bug
    issue.
    """
    status = criterion.status.lower()
    if status.startswith("built"):
        return True
    return status.startswith("not yet working") and BUG_ISSUE.search(status) is not None


def spec_acs(source: str) -> list[str]:
    """The spec criteria a Source cell names, one per criterion: "spec 004 AC1 to AC2" gives
    "spec 004 AC1" and "spec 004 AC2"."""
    names: list[str] = []
    for number, acs in SPEC_AC.findall(source):
        first, _, last = acs.partition(" to ")
        low = int(first[2:])
        high = int(last[2:]) if last else low
        names += [f"spec {number} AC{n}" for n in range(low, high + 1)]
    return names


def next_id(prefix: str, criteria: list[PageCriterion]) -> str:
    """The first id with this prefix that is above every number any page uses with it."""
    matches = [ID.match(item.id) for item in criteria]
    used = [int(m.group(2)) for m in matches if m and m.group(1) == prefix]
    return f"{prefix}-{max(used, default=0) + 1}"


def verdict(criterion: PageCriterion | None, criterion_id: str) -> tuple[bool, str]:
    """Whether the bug can be tied to this id, and the sentence the triage comment is built from."""
    if criterion is None:
        return False, (
            f"{criterion_id} is on no product page of the default branch: neither a spec AC nor "
            "a page criterion covers this bug."
        )
    if not counts_for_bug(criterion):
        return False, (
            f"{criterion_id} is {criterion.status} on {criterion.page}: it is not built yet, "
            "so no bug can break it."
        )
    names = [criterion_id, *spec_acs(criterion.source)]
    return True, f"{criterion_id} counts ({criterion.status}). Name: {' and '.join(names)}."
