"""python -m vidhi.cli.metrics_publish: saves already written metrics files to their branch. It
needs nothing installed.
"""

import argparse
import csv
from datetime import UTC, datetime
from pathlib import Path

from vidhi.cli.output import finish
from vidhi.core.outcome import Outcome
from vidhi.services.metrics_publish import append_summary, publish


def main() -> None:
    """Save the metrics files of this folder. Exit 0 ok, 1 failed, 2 a bad option."""
    parser = argparse.ArgumentParser(prog="metrics_publish", description="Publish the metrics.")
    parser.add_argument("--branch", required=True, help="the branch that holds the metrics")
    parser.add_argument("--summary", type=Path, metavar="FILE", help="append a summary to FILE")
    options = parser.parse_args()
    repo = Path.cwd()
    outcome = Outcome()
    try:
        with (repo / ".harness" / "metrics" / "prs.csv").open(encoding="utf-8", newline="") as file:
            count = sum(1 for _ in csv.DictReader(file))
    except OSError as error:
        outcome.code = 1
        outcome.warn(f"No metrics file to publish: {error}")
    else:
        today = datetime.now(UTC).date().isoformat()
        message = f"Metrics {today}: {count} PR{'' if count == 1 else 's'}"
        publish(outcome, repo, options.branch, message)
    if options.summary:
        append_summary(options.summary, outcome)
    finish(outcome)


if __name__ == "__main__":
    main()
