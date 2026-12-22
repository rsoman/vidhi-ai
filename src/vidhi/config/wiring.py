"""Builds the real clients, such as GitHub, from the environment."""

import os
from collections.abc import Callable

import httpx

from vidhi.adapters.app_token import AppTokenError, installed_app_slug, mint_agent_token
from vidhi.adapters.github_cli import AppCheckError
from vidhi.adapters.github_rest import GitHubClient
from vidhi.core.constants import AGENT_SLUG_VARIABLE, AGENT_TOKEN_VARIABLE
from vidhi.core.project import Project


class MissingTokenError(Exception):
    """No GitHub token is set; the commands report it and exit with code 2."""


def client_for(project: Project) -> GitHubClient:
    """A GitHub client for the project's repository, or MissingTokenError if no token is set."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise MissingTokenError(
            "Set GITHUB_TOKEN or GH_TOKEN (for example GITHUB_TOKEN=$(gh auth token))."
        )
    return GitHubClient(token=token, repository=project.repository)


def local_app_slug(repository: str) -> Callable[[], str]:
    """A check that gives the agent App's name on the owner's computer, or says why it cannot."""

    def check() -> str:
        """The slug of the App installed on the repository, or AppCheckError."""
        try:
            slug = installed_app_slug(os.environ, repository)
        except AppTokenError as error:
            raise AppCheckError(str(error)) from None
        if slug is None:
            raise AppCheckError("VIDHI_AGENT_KEY_FILE and VIDHI_AGENT_APP_ID are not set")
        return slug

    return check


def with_agent_token(
    source: dict[str, str],
    project: Project,
    *,
    transport: httpx.BaseTransport | None = None,
    now: float | None = None,
) -> dict[str, str]:
    """source with the agent App's token added, when the owner's computer can create one."""
    minted = mint_agent_token(source, project.repository, transport=transport, now=now)
    if minted is None:
        return source
    added = dict(source)
    added[AGENT_TOKEN_VARIABLE] = minted[AGENT_TOKEN_VARIABLE]
    added.setdefault(AGENT_SLUG_VARIABLE, minted[AGENT_SLUG_VARIABLE])
    return added
