"""harness-walkthrough-check --pr <n>: the walkthrough check, run in CI."""

import argparse
import sys
from pathlib import Path

from vidhi.cli.output import show
from vidhi.config.env import take_workflow_approvers, trusted_accounts
from vidhi.config.wiring import client_for
from vidhi.core.github import GitHubError
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.services.walkthrough import check_walkthrough


def main() -> None:
    """Run the check. A posted status exits 0 even when red, because the status is the gate."""
    parser = argparse.ArgumentParser(prog="harness-walkthrough-check")
    parser.add_argument("--pr", type=int, required=True)
    args = parser.parse_args()
    try:
        project = load_project(Path.cwd())
        take_workflow_approvers(project)
        outcome = check_walkthrough(
            client_for(project),
            pr=args.pr,
            project=project.id,
            trusted=trusted_accounts(project),
        )
    except (ProjectConfigError, GitHubError, ValueError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
    show(outcome)
    sys.exit(0)
