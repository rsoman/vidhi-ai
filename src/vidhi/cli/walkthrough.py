"""`harness-walkthrough-check --pr <n>`: the walkthrough gate, run in CI by walkthrough.yml.

It reads the arguments and the project settings, runs the check in
vidhi.services.walkthrough and prints what it found.
"""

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
    """Console entry point `harness-walkthrough-check --pr <n>`.

    Exit 0 when the status was posted, whatever it says: the commit status is the gate, and a red
    job on the push would stay red after the walkthrough comment turned the status green. Exit 1
    when the settings, the approvers or GitHub fail, so a broken check is never silent.
    """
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
