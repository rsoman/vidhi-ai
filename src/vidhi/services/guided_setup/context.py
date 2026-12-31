"""What the setup steps work on."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.app_token import AppTokenError, installed_app_slug
from vidhi.adapters.computer import Computer
from vidhi.adapters.github_cli import AppCheckError, Gh
from vidhi.core.project import SETTINGS_FILE, Project, ProjectConfigError, load_project
from vidhi.services.setup_files import remote_repository

# The values the computer keeps for the agent App and the approvers.
KEY_FILE = "VIDHI_AGENT_KEY_FILE"
APP_ID = "VIDHI_AGENT_APP_ID"
APPROVERS = "HARNESS_OWNER"

SETTINGS = SETTINGS_FILE.as_posix()
# GitHub's answer for something that is not there.
NOT_FOUND = 404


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
    # Writes the test images into the settings; takes the default image's name or "none".
    images: Callable[[Path, str], str]

    @property
    def repository(self) -> str:
        """owner/name of the project on GitHub, or ""."""
        return remote_repository(self.root)

    def saved(self) -> dict[str, str]:
        """The environment with the computer's saved values for the App."""
        values = dict(self.environ)
        for name in (KEY_FILE, APP_ID, APPROVERS):
            value = self.computer.variable(name)
            if value:
                values[name] = value
        return values

    def project(self) -> Project | None:
        """The project's settings, or None when they are missing or cannot be read."""
        try:
            return load_project(self.root)
        except ProjectConfigError:
            return None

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
