"""harness-metrics: writes the weekly metrics file from the project's PRs.

    GITHUB_TOKEN=$(gh auth token) HARNESS_OWNER=<login> VIDHI_AGENT_SLUG=<slug> harness-metrics

--since reads only PRs opened from that day, --export also writes the export, --publish saves
both to a branch and --summary adds what happened to a file.
"""

import argparse
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import NoReturn

from vidhi.adapters.metrics_source import GitHubMetricsSource
from vidhi.cli.output import fail, finish
from vidhi.config.env import approvers, take_workflow_approvers, trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.constants import AGENT_SLUG_VARIABLE
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.services.metrics import run_metrics
from vidhi.services.metrics_publish import append_summary
from vidhi.services.metrics_weekly import Delivery, run_weekly


def command_setup(
    command: str,
    *,
    since: date | None = None,
    summary: Path | None = None,
) -> tuple[Project, frozenset[str], frozenset[str], GitHubMetricsSource]:
    """What metrics and export need before reading anything. It exits with a clear message if
    something is missing.
    """

    def stop(message: object, code: int) -> NoReturn:
        """Say why the command cannot start, in the summary too, and exit with code."""
        if summary:
            outcome = Outcome(code=code)
            outcome.warn(str(message))
            append_summary(summary, outcome)
        fail(message, code)

    try:
        project = load_project(Path.cwd())
    except ProjectConfigError as error:
        stop(error, 1)
    take_workflow_approvers(project)
    try:
        # approvers() refuses a bot login: trusting one as the owner would let an App judge.
        owners = approvers(project)
    except ValueError as error:
        stop(error, 2)
    if not owners:
        stop(
            f"Set {project.owner_variable} to the approvers' GitHub logins, separated by commas: "
            "only their decisions judge findings.",
            2,
        )
    if not os.environ.get(AGENT_SLUG_VARIABLE):
        # Without it the agent App's run records and summaries would all be ignored, and the
        # output would quietly show no AI work at all.
        stop(
            f"Set {AGENT_SLUG_VARIABLE} to the agent App's slug: only its records are trusted "
            f"by {command}.",
            2,
        )
    try:
        trusted = trusted_accounts(project)
        source = GitHubMetricsSource(client_for(project), since=since)
    except (ValueError, MissingTokenError) as error:
        stop(error, 2)
    return project, owners, trusted, source


def _options(arguments: list[str]) -> argparse.Namespace:
    """The command's options. Saving only part of the history is refused."""
    parser = argparse.ArgumentParser(prog="harness-metrics", description="Write the metrics.")
    parser.add_argument("--since", type=date.fromisoformat, help="YYYY-MM-DD: PRs opened since")
    parser.add_argument("--export", action="store_true", help="also write export.jsonl")
    parser.add_argument("--publish", metavar="BRANCH", help="commit both files to this branch")
    parser.add_argument("--summary", type=Path, metavar="FILE", help="append a summary to FILE")
    options = parser.parse_args(arguments)
    if options.publish and options.since:
        parser.error("--publish keeps the whole history, so it cannot be used with --since")
    return options


def main() -> None:
    """Run harness-metrics. Exit 0 ok, 1 failed, 2 setup missing or a bad option."""
    options = _options(sys.argv[1:])
    project, owners, trusted, source = command_setup(
        "harness-metrics", since=options.since, summary=options.summary
    )
    if not (options.export or options.publish or options.summary):
        out = project.root / ".harness" / "metrics" / "prs.csv"
        finish(
            run_metrics(
                source,
                project=project,
                approvers=owners,
                trusted=trusted,
                out=out,
                partial=options.since is not None,
            )
        )
    delivery = Delivery(
        options.publish,
        options.summary,
        datetime.now(UTC).date(),
        partial=options.since is not None,
    )
    finish(
        run_weekly(source, project=project, approvers=owners, trusted=trusted, delivery=delivery)
    )
