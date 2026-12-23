"""harness-test-dispute: the only way the engineer asks to change a frozen test.

harness-test-dispute <pr> < dispute.json

dispute.json is a list: [{"test": "test_adds", "file": "tests/test_sum.py", "change": "..."}].
"""

import argparse
import sys
from pathlib import Path

from vidhi.cli.output import fail, finish
from vidhi.config.env import approvers, trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.services.test_dispute import raise_dispute


def main() -> None:
    """Run harness-test-dispute, used by the engineer during a step."""
    parser = argparse.ArgumentParser(prog="harness-test-dispute")
    parser.add_argument("pr", type=int, help="the PR")
    args = parser.parse_args()
    try:
        project = load_project(Path.cwd())
        github = client_for(project)
        context = PrContext(project, github, approvers(project), trusted_accounts(project))
        outcome = raise_dispute(context, args.pr, sys.stdin.read())
    except MissingTokenError as error:
        fail(error, 2)
    except (ProjectConfigError, GitHubError, ValueError) as error:
        fail(error, 1)
    finish(outcome)
