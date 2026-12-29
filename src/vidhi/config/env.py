"""What the harness reads from the environment. Only this layer reads environment settings."""

import os
import re
from collections.abc import Mapping
from pathlib import Path

from vidhi.adapters.transcripts import DEFAULT_FOLDER, FOLDER_VARIABLE
from vidhi.core.constants import (
    ACTIONS_BOT,
    AGENT_SLUG_VARIABLE,
    SETTINGS_VARIABLE,
    STEP_BRANCH_VARIABLE,
)
from vidhi.core.issue_account import ACCOUNT_VARIABLE, BY_COMMAND_VARIABLE
from vidhi.core.project import Project

# App slugs are lower-case letters, digits and hyphens, starting with a letter or digit.
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")


def trusted_accounts(project: Project) -> frozenset[str]:
    """The logins whose comments are believed: the approvers, the agent App and GitHub Actions."""
    trusted = {ACTIONS_BOT, *approvers(project)}
    slug = os.environ.get(AGENT_SLUG_VARIABLE, "")
    if slug:
        if not SLUG.fullmatch(slug):
            raise ValueError(f"{AGENT_SLUG_VARIABLE} is not a GitHub App slug: {slug!r}")
        trusted.add(f"{slug}[bot]")
    return frozenset(trusted)


def take_workflow_approvers(project: Project) -> None:
    """Copy the approvers a workflow sent into the setting the project names."""
    set_default(project.owner_variable, os.environ.get("HARNESS_OWNER", ""))


def approvers(project: Project) -> frozenset[str]:
    """The logins that may approve, from the setting the project names. A bot can never be one."""
    names = os.environ.get(project.owner_variable, "")
    stripped_names: list[str] = []
    for name in names.split(","):
        stripped = name.strip()
        # An empty string is false, so this skips the pieces around stray commas.
        if stripped:
            if stripped.endswith("[bot]"):
                raise ValueError(
                    f"{project.owner_variable} may not include a bot login: {stripped!r}"
                )
            stripped_names.append(stripped)
    return frozenset(stripped_names)


def settings_folder(project: Path) -> Path:
    """Where the project's settings are read: the folder the harness names, else the project."""
    return Path(os.environ.get(SETTINGS_VARIABLE) or project)


def generic_dir() -> Path | None:
    """The folder of the harness's own rules, or None."""
    if os.environ.get("VIDHI_RULES_DIR"):
        return Path(os.environ["VIDHI_RULES_DIR"])
    if os.environ.get("CLAUDE_PLUGIN_ROOT"):
        return Path(os.environ["CLAUDE_PLUGIN_ROOT"]) / "rules"
    # This module sits one folder below the package root (vidhi/<layer>/), so go up twice.
    package = Path(__file__).resolve().parents[1]
    for folder in (package / "_rules", package.parents[1] / "rules"):
        if folder.is_dir():
            return folder
    return None


def project_dir() -> Path:
    """The project's root: CLAUDE_PROJECT_DIR when Claude Code runs the command, else the
    current folder."""
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())


def run_role() -> str | None:
    """The role of the team run this process belongs to (HARNESS_ROLE), or None outside one."""
    return os.environ.get("HARNESS_ROLE") or None


def door_socket() -> str:
    """The socket of the harness's proxy, inside the team's container; empty elsewhere."""
    return os.environ.get("VIDHI_DOOR", "")


def step_branch() -> str:
    """The branch named for a command run on the container's behalf; empty elsewhere."""
    return os.environ.get(STEP_BRANCH_VARIABLE, "")


def issues_by_command_only() -> bool:
    """Whether this run may open issues only with the harness's command: a terminal interview,
    which keeps an account of them, or an onboarding.
    """
    return bool(os.environ.get(ACCOUNT_VARIABLE) or os.environ.get(BY_COMMAND_VARIABLE))


def plugin_folder() -> Path | None:
    """The folder to load the plugin from, when VIDHI_PLUGIN_DIR names one. Without it, the
    installed plugin is used."""
    folder = os.environ.get("VIDHI_PLUGIN_DIR", "")
    return Path(folder) if folder else None


def environment() -> Mapping[str, str]:
    """The whole process environment, for code that passes it on (a child process's environment,
    or a check of several variables at once). Everything else asks for one named value above."""
    return os.environ


def set_default(name: str, value: str) -> None:
    """Set an environment value, unless it is already set."""
    os.environ.setdefault(name, value)


def transcripts_folder() -> Path:
    """The folder transcripts are saved in: VIDHI_TRANSCRIPTS_DIR if set, else the default
    (~/.vidhi/transcripts)."""
    chosen = os.environ.get(FOLDER_VARIABLE)
    return Path(chosen) if chosen else DEFAULT_FOLDER
