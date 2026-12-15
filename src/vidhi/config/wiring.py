"""Builds the real outside-world clients from the environment, for the command-line entry points.

Why: this is the one place that knows which concrete client goes with which job. Services take
a client through a protocol, so tests hand them a fake, and nothing below this layer needs to
know where a token comes from.
"""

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


def local_app_slug(repository: str) -> Callable[[], str]:
    """The agent App check on the owner's machine: sign in as the App with the local key
    (VIDHI_AGENT_KEY_FILE, VIDHI_AGENT_APP_ID) and ask GitHub for its installation on the
    repository (ADR 0004). Any failure, including no key set, makes the check "not checked"."""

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
    """source with the agent App's token added, when the owner's machine can mint one.

    Why: on the owner's machine nothing else gives the team run its own GitHub identity; without
    it a local run could not post or push at all (ADR 0001 section 6, spec 001 AC26).

    How: mint_agent_token returns VIDHI_AGENT_TOKEN and the App's slug, or None (Actions already
    set the token, or no key file is set). The token is added; the slug only when the owner set
    none, since an explicit VIDHI_AGENT_SLUG is the owner's choice. minimal_env then passes the
    token on as GH_TOKEN and leaves the key's variables out. transport and now are for tests.
    """
    minted = mint_agent_token(source, project.repository, transport=transport, now=now)
    if minted is None:
        return source
    added = dict(source)
    added[AGENT_TOKEN_VARIABLE] = minted[AGENT_TOKEN_VARIABLE]
    added.setdefault(AGENT_SLUG_VARIABLE, minted[AGENT_SLUG_VARIABLE])
    return added
