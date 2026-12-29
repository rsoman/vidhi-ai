"""What a ticket has taken so far, added up from its run records, as one line for people."""

from dataclasses import dataclass
from decimal import Decimal

from vidhi.core.markers import Marker
from vidhi.core.run_figures import run_figures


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
    seconds = turns = no_time = no_turns = no_cost = 0
    cost = Decimal(0)
    for record in records:
        fields = record.fields
        unknown_usage = fields.get("usage") == "unknown"
        # A run that used no Claude has nothing to add and nothing missing.
        if fields.get("harness") == "none" and not unknown_usage:
            continue
        seconds += int(fields.get("duration_s", 0))
        turns += int(fields.get("turns", 0))
        cost += Decimal(str(fields.get("est_usd", 0)))
        time_is_zero = fields.get("duration_s", 0) == 0
        no_time += "duration_s" not in fields or (unknown_usage and time_is_zero)
        no_turns += "turns" not in fields
        # "usage_on" says that another issue's record holds the cost, so it is not missing.
        no_cost += "est_usd" not in fields and "usage_on" not in fields
    return Totals(len(records), seconds, turns, cost, no_time, no_turns, no_cost)


def totals_line(totals: Totals) -> str:
    """The totals as one line, with a note that names each figure some runs do not know."""
    line = _runs(totals.runs)
    figures = run_figures(
        duration_s=totals.seconds, turns=totals.turns, cost_usd=float(totals.cost)
    )
    if figures:
        line += f", {figures}"
    gaps = (("time", totals.no_time), ("turns", totals.no_turns), ("cost", totals.no_cost))
    missing = [f"{name} not known for {_runs(count)}" for name, count in gaps if count]
    if missing:
        line += f" ({', '.join(missing)})"
    return line


def _runs(count: int) -> str:
    """A number of runs in words."""
    return "1 run" if count == 1 else f"{count} runs"
