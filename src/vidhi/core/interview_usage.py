"""Adds up the usage reports Claude Code sends during the interview in the terminal. Only token
counts, costs and model names are read; everything else in a report is dropped.
"""

import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

USED_METRIC = "claude_code.token.usage"
COST_METRIC = "claude_code.cost.usage"
# Claude Code's names for the four kinds of token.
KINDS = ("input", "output", "cacheRead", "cacheCreation")
# The report's code for "what was added since the last report", as opposed to a running total.
ADDED_SINCE_LAST = 1


@dataclass(frozen=True)
class Point:
    """One amount from a report: a token kind, or "cost" in dollars, for one model."""

    kind: str
    model: str
    amount: float


@dataclass(frozen=True)
class InterviewUsage:
    """What an interview used. When problem is set the numbers are not known, and it says why."""

    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0
    est_usd: float = 0.0
    models: tuple[str, ...] = ()
    problem: str = ""


def read_report(body: bytes) -> list[Point]:
    """The token and cost amounts in one report. Raises ValueError when it cannot be understood."""
    try:
        data: Any = json.loads(body)
        points: list[Point] = []
        for resource in data["resourceMetrics"]:
            for scope in resource["scopeMetrics"]:
                for metric in scope["metrics"]:
                    points.extend(_points(metric))
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("the report has an unexpected shape") from error
    return points


def total_usage(points: Iterable[Point]) -> InterviewUsage:
    """Add the amounts up. Without both token counts and a cost the usage is not known."""
    totals: dict[str, float] = {}
    models: set[str] = set()
    for point in points:
        totals[point.kind] = totals.get(point.kind, 0) + point.amount
        models.add(point.model)
    if "cost" not in totals or not any(kind in totals for kind in KINDS):
        return InterviewUsage(problem="Claude Code did not report both tokens and cost")
    return InterviewUsage(
        input=round(totals.get("input", 0)),
        output=round(totals.get("output", 0)),
        cache_read=round(totals.get("cacheRead", 0)),
        cache_write=round(totals.get("cacheCreation", 0)),
        est_usd=totals["cost"],
        models=tuple(sorted(models)),
    )


def _points(metric: dict[str, Any]) -> list[Point]:
    """The amounts of one measure, or none when it is not about tokens or cost."""
    name = metric["name"]
    if name not in (USED_METRIC, COST_METRIC):
        return []
    series = metric["sum"]
    if series["aggregationTemporality"] != ADDED_SINCE_LAST:
        raise ValueError("the report holds running totals")
    points: list[Point] = []
    for item in series["dataPoints"]:
        labels = {a["key"]: a["value"].get("stringValue", "") for a in item["attributes"]}
        kind = "cost" if name == COST_METRIC else labels.get("type")
        if kind != "cost" and kind not in KINDS:
            raise ValueError("the report has a kind of token the harness does not know")
        # Whole numbers may be written as text, under "asInt".
        amount = float(item["asInt"] if "asInt" in item else item["asDouble"])
        if not math.isfinite(amount) or amount < 0:
            raise ValueError("the report has an amount that makes no sense")
        points.append(Point(str(kind), str(labels.get("model", "")), amount))
    return points
