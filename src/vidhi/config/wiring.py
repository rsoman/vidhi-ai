"""Builds the real clients, such as GitHub, from the environment."""

import os
from collections.abc import Callable

import httpx

from vidhi.adapters.app_token import AppTokenError, installed_app_slug, mint_agent_token
from vidhi.adapters.computer import Computer, this_computer
from vidhi.adapters.github_apps import GitHubApps, OwnerApps
from vidhi.adapters.github_cli import AppCheckError, Gh, GhCli
from vidhi.adapters.github_issues import IssueClient
from vidhi.adapters.github_pipeline import PipelineClient
from vidhi.adapters.github_rules import RuleClient
from vidhi.config.env import environment
from vidhi.core.constants import AGENT_SLUG_VARIABLE, AGENT_TOKEN_VARIABLE, ISOLATE_VARIABLE
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.project import Project


class MissingTokenError(Exception):
    """No GitHub token is set; the commands report it and exit with code 2."""


def uses_containers() -> bool:
    """Whether tests run in containers: on GitHub, and in a team run the harness started there."""
    source = environment()
    return source.get("GITHUB_ACTIONS") == "true" or bool(source.get(ISOLATE_VARIABLE))


def client_for(project: Project) -> IssueClient:
    """A GitHub client for the project's repository, or MissingTokenError if no token is set."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise MissingTokenError(
            "Set GITHUB_TOKEN or GH_TOKEN (for example GITHUB_TOKEN=$(gh auth token))."
        )
    return IssueClient(token=token, repository=project.repository)


def team_client(project: Project) -> PipelineClient:
    """A client for the team's GitHub commands, or MissingTokenError if no token is set."""
    client_for(project)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    return PipelineClient(token=token, repository=project.repository)


def rule_client(project: Project) -> RuleClient:
    """A client that can add a rule, or MissingTokenError if no token is set."""
    client_for(project)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    return RuleClient(token=token, repository=project.repository)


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


def app_context(context: PrContext[GitHub]) -> PrContext[GitHub]:
    """The same context, writing to GitHub as the agent App, whose comments it then believes."""
    source = with_agent_token(dict(environment()), context.project)
    token = source.get(AGENT_TOKEN_VARIABLE)
    # Without the App's name its own status comment is not recognised, and a second one is posted.
    slug = source.get(AGENT_SLUG_VARIABLE)
    if not token or not slug:
        raise MissingTokenError(
            "no access as the agent App: set VIDHI_AGENT_KEY_FILE and VIDHI_AGENT_APP_ID, or "
            f"{AGENT_TOKEN_VARIABLE} and {AGENT_SLUG_VARIABLE}"
        )
    github = IssueClient(token=token, repository=context.project.repository)
    return PrContext(context.project, github, context.approvers, context.trusted | {f"{slug}[bot]"})


def owner_github() -> Gh:
    """GitHub as the owner is signed in to it on this computer."""
    return GhCli()


def owner_computer() -> Computer:
    """The computer the command runs on."""
    return this_computer()


def owner_apps() -> GitHubApps:
    """GitHub as the guided setup uses it for agent Apps."""
    return OwnerApps(this_computer())
