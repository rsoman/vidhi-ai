"""`harness-metrics`: writes the weekly metrics file from the project's PRs on GitHub.

    GITHUB_TOKEN=$(gh auth token) HARNESS_OWNER=<login> VIDHI_AGENT_SLUG=<slug> harness-metrics

command_setup is shared with harness-export (vidhi.cli.export): both need the same project,
approvers, trusted accounts and GitHub source before they read anything. The work itself is in
vidhi.services.metrics.
"""

import os
from pathlib import Path

from vidhi.adapters.metrics_source import GitHubMetricsSource
from vidhi.cli.output import fail, finish
from vidhi.config.env import approvers, trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.constants import AGENT_SLUG_VARIABLE
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.services.metrics import run_metrics


def command_setup(
    command: str,
) -> tuple[Project, frozenset[str], frozenset[str], GitHubMetricsSource]:
    """What harness-metrics and harness-export both need before they read anything: the project,
    the approvers' logins (vidhi.config.env.approvers), the trusted accounts and a GitHub source.

    Exits with a clear message when any of them is missing or unusable: 1 for broken settings; 2
    for a missing variable or token, no approver, an approver login that is a bot, or a slug
    GitHub could not have issued.

    Why: both commands judge findings by the owner's word (any approver's) and trust only the
    approvers, the agent App and GitHub Actions, so both refuse to run without an approver or the
    App's slug.
    """
    try:
        project = load_project(Path.cwd())
    except ProjectConfigError as error:
        fail(error, 1)
    try:
        # approvers() refuses a bot login: trusting one as the owner would let an App judge.
        owners = approvers(project)
    except ValueError as error:
        fail(error, 2)
    if not owners:
        fail(
            f"Set {project.owner_variable} to the approvers' GitHub logins, separated by commas: "
            "only their decisions judge findings.",
            2,
        )
    if not os.environ.get(AGENT_SLUG_VARIABLE):
        # Without it the agent App's run records and summaries would all be ignored, and the
        # output would quietly show no AI work at all.
        fail(
            f"Set {AGENT_SLUG_VARIABLE} to the agent App's slug: only its records are trusted "
            f"by {command}.",
            2,
        )
    try:
        trusted = trusted_accounts(project)
        source = GitHubMetricsSource(client_for(project))
    except (ValueError, MissingTokenError) as error:
        fail(error, 2)
    return project, owners, trusted, source


def main() -> None:
    """Console entry point `harness-metrics`: writes `.harness/metrics/prs.csv`.

    Exit 0 ok, 1 failed, 2 setup missing.
    """
    project, owners, trusted, source = command_setup("harness-metrics")
    out = project.root / ".harness" / "metrics" / "prs.csv"
    finish(run_metrics(source, project=project, approvers=owners, trusted=trusted, out=out))
