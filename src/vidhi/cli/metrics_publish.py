"""`python -m vidhi.cli.metrics_publish`: commits already written metrics files to their branch.

The weekly workflow runs this in the one job that holds the write key, on the runner's own Python
with nothing installed, after another job has read GitHub and written the files.
"""

import argparse
import csv
from datetime import UTC, datetime
from pathlib import Path

from vidhi.cli.output import finish
from vidhi.core.outcome import Outcome
from vidhi.services.metrics_publish import append_summary, publish


def main() -> None:
    """Publish .harness/metrics of the current folder. Exit 0 ok, 1 failed, 2 a bad option.

    How: count the rows of the metrics file for the commit message, publish both files, and add
    what happened to the summary file when one is given.
    """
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
