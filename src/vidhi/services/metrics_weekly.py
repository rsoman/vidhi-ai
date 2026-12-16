"""The weekly run: the metrics file and the export from one read of GitHub, then optionally kept on
a branch of their own and summarised for the run page.

The two files are made by the same services as `harness-metrics` and `harness-export`; this module
only reads once for both, and publishes when both succeeded.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from vidhi.adapters.git_branch import PublishError, publish_files
from vidhi.core.outcome import Outcome
from vidhi.core.pr_record import MetricsSource, PrRecord
from vidhi.core.project import Project
from vidhi.services.export import run_export
from vidhi.services.metrics import run_metrics


class ReadOnce:
    """A metrics source that asks the real one for the PRs only the first time.

    Why: each PR costs several requests and a workflow's token has an hourly limit; it also makes
    both files describe the same moment.
    """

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


def run_weekly(
    source: MetricsSource,
    *,
    project: Project,
    approvers: frozenset[str],
    trusted: frozenset[str],
    delivery: Delivery,
) -> Outcome:
    """Write both files, publish them to the branch delivery names, and append the summary.

    How: stop at the first failure, so a branch never gets one new file beside an old one. The
    summary is written whatever happens, because it is where the owner sees why a run failed.
    """
    once = ReadOnce(source)
    folder = project.root / ".harness" / "metrics"
    files = {name: folder / name for name in ("prs.csv", "export.jsonl")}
    outcome = run_metrics(
        once,
        project=project,
        approvers=approvers,
        trusted=trusted,
        out=files["prs.csv"],
    )
    if outcome.code == 0:
        exported = run_export(
            once,
            project=project,
            approvers=approvers,
            trusted=trusted,
            out=files["export.jsonl"],
        )
        outcome.include(exported)
        outcome.code = exported.code
    if outcome.code == 0 and delivery.publish:
        count = len(once.metric_prs())
        message = f"Metrics {delivery.today.isoformat()}: {count} PR{'' if count == 1 else 's'}"
        _publish(outcome, project.root, delivery.publish, files, message)
    if delivery.summary:
        _append_summary(delivery.summary, outcome)
    return outcome


def _publish(
    outcome: Outcome, repo: Path, branch: str, files: dict[str, Path], message: str
) -> None:
    """Commit the files to the branch and say what happened; a refusal fails the outcome."""
    try:
        changed = publish_files(repo, branch, files, message)
    except PublishError as error:
        outcome.warn(f"Branch {branch} unchanged: {error}")
        outcome.code = 1
        return
    outcome.say(
        f"Published to {branch}." if changed else f"Nothing changed, so no commit on {branch}."
    )


def _append_summary(summary: Path, outcome: Outcome) -> None:
    """Add the run's lines to the summary file as a markdown list, keeping what is there."""
    title = "## vidhi metrics" + ("" if outcome.code == 0 else ": failed")
    lines = [f"- {line.text.strip()}" for line in outcome.lines]
    with summary.open("a", encoding="utf-8") as file:
        file.write("\n".join([title, "", *lines, ""]))
