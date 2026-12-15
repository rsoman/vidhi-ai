"""Builds the real outside-world clients from the environment, for the command-line entry points.

Why: this is the one place that knows which concrete client goes with which job. Services take
a client through a protocol, so tests hand them a fake, and nothing below this layer needs to
know where a token comes from.
"""

import os

from vidhi.adapters.github_rest import GitHubClient
from vidhi.core.project import Project


class MissingTokenError(Exception):
    """No GitHub token is set; the commands report it and exit with code 2."""


def client_for(project: Project) -> GitHubClient:
    """A GitHub client for the project's repository; raises MissingTokenError if no token is set.

    Why two names: the owner runs the commands with GITHUB_TOKEN, while inside a team run the
    agent App's token is GH_TOKEN (see minimal_env) and harness-ledger must work there too.
    GITHUB_TOKEN wins when both are set, as before.
    """
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise MissingTokenError(
            "Set GITHUB_TOKEN or GH_TOKEN (for example GITHUB_TOKEN=$(gh auth token))."
        )
    return GitHubClient(token=token, repository=project.repository)
