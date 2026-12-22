"""`harness-metrics`: writes the weekly metrics file from the project's PRs on GitHub.

    GITHUB_TOKEN=$(gh auth token) HARNESS_OWNER=<login> VIDHI_AGENT_SLUG=<slug> harness-metrics

Options: --since reads only PRs opened from that day; --export also writes the export from the same
reads; --publish commits both files to a branch of their own; --summary appends what happened to a
file (the workflow's run page).

command_setup is shared with harness-export (vidhi.cli.export): both need the same project,
approvers, trusted accounts and GitHub source before they read anything. The work itself is in
vidhi.services.metrics.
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
    """What harness-metrics and harness-export both need before they read anything: the project,
    the approvers' logins (vidhi.config.env.approvers), the trusted accounts and a GitHub source.

    Exits with a clear message when any of them is missing or unusable: 1 for broken settings; 2
    for a missing variable or token, no approver, an approver login that is a bot, or a slug
    GitHub could not have issued.

    Why: both commands judge findings by the owner's word (any approver's) and trust only the
    approvers, the agent App and GitHub Actions, so both refuse to run without an approver or the
    App's slug. since limits the source to PRs opened from that day. With summary, the reason for
    stopping is also added to that file.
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
    """The command's options. A bad one exits 2, before anything is read.

    Publishing a period that has a start date is refused, because it would replace the kept full
    history with a part of it.
    """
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
    """Console entry point `harness-metrics`: writes `.harness/metrics/prs.csv`, and with options
    the export too, published to a branch or summarised in a file.

    Exit 0 ok, 1 failed, 2 setup missing or a bad option.
    """
    options = _options(sys.argv[1:])
    project, owners, trusted, source = command_setup(
        "harness-metrics", since=options.since, summary=options.summary
    )
    if not (options.export or options.publish or options.summary):
        out = project.root / ".harness" / "metrics" / "prs.csv"
        finish(run_metrics(source, project=project, approvers=owners, trusted=trusted, out=out))
    delivery = Delivery(options.publish, options.summary, datetime.now(UTC).date())
    finish(
        run_weekly(source, project=project, approvers=owners, trusted=trusted, delivery=delivery)
    )
