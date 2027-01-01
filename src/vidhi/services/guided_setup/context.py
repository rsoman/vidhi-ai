"""What the setup steps work on."""

import base64
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.app_token import AppTokenError, installed_app_slug
from vidhi.adapters.computer import Computer
from vidhi.adapters.git_publish import GitFailed, git
from vidhi.adapters.github_apps import GitHubApps
from vidhi.adapters.github_cli import AppCheckError, Gh
from vidhi.core.project import (
    SETTINGS_FILE,
    Project,
    ProjectConfigError,
    load_project,
    parse_project,
)
from vidhi.services.guided_setup.pulls import open_setup_pull
from vidhi.services.setup_files import SetupError, remote_repository
from vidhi.services.setup_images import name_images

# The values the computer keeps for the agent App and the approvers.
KEY_FILE = "VIDHI_AGENT_KEY_FILE"
APP_ID = "VIDHI_AGENT_APP_ID"
APPROVERS = "HARNESS_OWNER"

SETTINGS = SETTINGS_FILE.as_posix()
# GitHub's answer for something that is not there.
NOT_FOUND = 404


@dataclass(frozen=True)
class Account:
    """The account that owns the repository."""

    login: str
    organization: bool

    def installations_page(self) -> str:
        """Where changed permissions of an installed App are accepted."""
        start = f"organizations/{self.login}/" if self.organization else ""
        return f"https://github.com/{start}settings/installations"

    def app_page(self, slug: str) -> str:
        """The page of an App's settings on this account."""
        start = f"organizations/{self.login}/" if self.organization else ""
        return f"https://github.com/{start}settings/apps/{slug}"


@dataclass
class Context:
    """The project folder, GitHub, the computer and the harness's own folders."""

    root: Path
    gh: Gh
    computer: Computer
    environ: Mapping[str, str]
    version: str
    template_dir: Path
    rules_dir: Path
    # Why Claude cannot be used here, or "".
    claude_problem: Callable[[], str]
    # The agent App's name, from its key, when it is installed on the repository.
    app_slug: Callable[[str, Mapping[str, str]], str]
    # Reads and creates agent Apps.
    apps: GitHubApps
    # Writes the test images into the settings; takes the default image's name or "none".
    images: Callable[[Path, str], str] = name_images
    # The address Git pushes to and copies from for a repository.
    remote_url: Callable[[str], str] = field(
        default=lambda repository: f"https://github.com/{repository}.git"
    )

    @property
    def repository(self) -> str:
        """owner/name of the project on GitHub, or ""."""
        return remote_repository(self.root)

    def account(self) -> Account | None:
        """Who owns the repository, or None when GitHub cannot be read."""
        result = self.gh.api("GET", f"repos/{self.repository}")
        if not result.ok:
            return None
        owner = cast(dict[str, Any], cast(dict[str, Any], result.data).get("owner") or {})
        login = str(owner.get("login") or self.repository.split("/")[0])
        return Account(login, owner.get("type") == "Organization")

    def login(self) -> str:
        """Who is signed in to GitHub, or ""."""
        result = self.gh.api("GET", "user")
        return str(cast(dict[str, Any], result.data).get("login", "")) if result.ok else ""

    def head(self) -> str:
        """The folder's current commit, or "" when there is none."""
        try:
            return git(self.root, "rev-parse", "--verify", "-q", "HEAD").strip()
        except GitFailed:
            return ""

    def saved(self) -> dict[str, str]:
        """The environment with the computer's saved values for the App."""
        values = dict(self.environ)
        for name in (KEY_FILE, APP_ID, APPROVERS):
            value = self.computer.variable(name)
            if value:
                values[name] = value
        return values

    def project(self) -> Project | None:
        """The project's settings, from the folder or else from GitHub; None when neither has
        them or they cannot be read."""
        try:
            if (self.root / SETTINGS_FILE).is_file():
                return load_project(self.root)
            text = self.github_file(SETTINGS)
            return None if text is None else parse_project(text, self.root)
        except ProjectConfigError:
            return None

    def setup_branch(self) -> str:
        """The branch of the open setup pull request, or "" when there is none."""
        pull = open_setup_pull(self)
        return pull.branch if pull else ""

    def github_file(self, path: str) -> str | None:
        """A file as GitHub has it: on the default branch, else on the setup pull request."""
        repository = self.repository
        if not repository:
            return None
        address = f"repos/{repository}/contents/{path}"
        result = self.gh.api("GET", address)
        if result.status == NOT_FOUND:
            try:
                branch = self.setup_branch()
            except SetupError:
                return None
            if branch:
                result = self.gh.api("GET", f"{address}?ref={branch}")
        if not result.ok:
            return None
        content = str(cast(dict[str, Any], result.data).get("content", ""))
        return base64.b64decode(content).decode("utf-8", errors="replace")

    def has_file(self, path: str) -> bool:
        """Whether the folder or GitHub holds a file."""
        return (self.root / path).is_file() or self.github_file(path) is not None

    def guide(self, part: str) -> str:
        """The setup guide's address for this version."""
        return f"https://github.com/rsoman/vidhi-ai/blob/v{self.version}/docs/setup-guide.md#{part}"


def app_slug_on(repository: str, environ: Mapping[str, str]) -> str:
    """The name of the App installed on the repository, or AppCheckError saying why it cannot be
    read."""
    try:
        slug = installed_app_slug(environ, repository)
    except AppTokenError as error:
        raise AppCheckError(str(error)) from None
    if slug is None:
        raise AppCheckError("The computer has no key file for the agent App.")
    return slug
