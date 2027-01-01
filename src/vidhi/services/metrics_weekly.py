"""The weekly run: makes the metrics file and export from one read of GitHub, then saves and
summarises them.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from vidhi.core.outcome import Outcome
from vidhi.core.pr_record import MetricsSource, PrRecord
from vidhi.core.project import Project
from vidhi.services.export import run_export
from vidhi.services.metrics import run_metrics
from vidhi.services.metrics_publish import FILES, append_summary, publish


class ReadOnce:
    """Reads the PRs only once, to save GitHub calls and so both files show the same moment."""

    def __init__(self, source: MetricsSource) -> None:
        """Wrap source; nothing is read yet."""
        self._source = source
        self._prs: list[PrRecord] | None = None

    def metric_prs(self) -> list[PrRecord]:
        """The PRs, read once and then remembered. A failed read is not remembered."""
        if self._prs is None:
            self._prs = self._source.metric_prs()
        return self._prs

    def escaped_defect_bodies(self) -> list[str]:
        """Passed straight through: only the metrics file asks for them."""
        return self._source.escaped_defect_bodies()


@dataclass(frozen=True)
class Delivery:
    """Where a run's result goes: the branch to publish to (or none), the file to append the
    summary to (or none), and the day that dates the commit."""

    publish: str | None
    summary: Path | None
    today: date
    # Whether only part of the history is read, so no ticket can be called clean.
    partial: bool = False


def run_weekly(
    source: MetricsSource,
    *,
    project: Project,
    approvers: frozenset[str],
    trusted: frozenset[str],
    delivery: Delivery,
) -> Outcome:
    """Write both files, save them to the branch and add the summary. It stops at
    the first failure.
    """
    once = ReadOnce(source)
    folder = project.root / ".harness" / "metrics"
    files = {name: folder / name for name in FILES}
    outcome = run_metrics(
        once,
        project=project,
        approvers=approvers,
        trusted=trusted,
        out=files["prs.csv"],
        partial=delivery.partial,
    )
    if outcome.code == 0:
        exported = run_export(
            once,
            project=project,
            approvers=approvers,
            trusted=trusted,
            out=files["export.jsonl"],
            partial=delivery.partial,
        )
        outcome.include(exported)
        outcome.code = exported.code
    if outcome.code == 0 and delivery.publish:
        count = len(once.metric_prs())
        message = f"Metrics {delivery.today.isoformat()}: {count} PR{'' if count == 1 else 's'}"
        publish(outcome, project.root, delivery.publish, message)
    if delivery.summary:
        append_summary(delivery.summary, outcome)
    return outcome
