"""What a ticket has taken so far, added up from its run records, as one line for people."""

from dataclasses import dataclass
from decimal import Decimal

from vidhi.core.markers import Marker


@dataclass(frozen=True)
class ClosingLines:
    """An issue or PR by number, and the issues its description says it closes."""

    number: int
    is_pr: bool
    closes: tuple[int, ...] = ()


@dataclass(frozen=True)
class Totals:
    """A ticket's runs, time, turns and cost, and how many runs do not know each figure."""

    runs: int
    seconds: int
    turns: int
    cost: Decimal
    no_time: int
    no_turns: int
    no_cost: int


def add_up(records: list[Marker]) -> Totals:
    """Add up the figures the run records hold."""
    raise NotImplementedError


def totals_line(totals: Totals) -> str:
    """The totals as one line, with a note that names each figure some runs do not know."""
    raise NotImplementedError
