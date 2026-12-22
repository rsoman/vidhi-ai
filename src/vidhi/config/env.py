"""What the harness reads from the environment: approvers, trusted accounts, the rules folder.

Why one module: the rule is that only the configuration layer reads environment variables, so the
step runner, the ledger command, the metrics and the test guard all get these lists from here
instead of each reading the environment their own way.
"""

import os
import re
from collections.abc import Mapping
from pathlib import Path

from vidhi.adapters.transcripts import DEFAULT_FOLDER, FOLDER_VARIABLE
from vidhi.core.constants import ACTIONS_BOT, AGENT_SLUG_VARIABLE
from vidhi.core.project import Project

# App slugs are lower-case letters, digits and hyphens, starting with a letter or digit.
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")


def trusted_accounts(project: Project) -> frozenset[str]:
    """The logins whose comments the harness trusts: every approver, the project's agent App and
    GitHub Actions.

    Why: run records, freeze points and owner commands are read from PR comments, which anyone
    with access could post; only these authors count.

    How: the approvers come from approvers(project). The agent App's login is "<slug>[bot]" with the
    slug from VIDHI_AGENT_SLUG, never a fixed name, so each project can name its App freely. A slug
    GitHub could not have issued raises ValueError instead of being trusted.
    """
    trusted = {ACTIONS_BOT, *approvers(project)}
    slug = os.environ.get(AGENT_SLUG_VARIABLE, "")
    if slug:
        if not SLUG.fullmatch(slug):
            raise ValueError(f"{AGENT_SLUG_VARIABLE} is not a GitHub App slug: {slug!r}")
        trusted.add(f"{slug}[bot]")
    return frozenset(trusted)


def take_workflow_approvers(project: Project) -> None:
    """Copy the approvers a workflow sent into the variable the project's settings name.

    The workflows always send them as HARNESS_OWNER. A value already set under the project's
    name is kept.
    """
    set_default(project.owner_variable, os.environ.get("HARNESS_OWNER", ""))


def approvers(project: Project) -> frozenset[str]:
    """The logins of the project's approvers, read from the variable the settings name.

    Why: a gate passes only on a comment from a person the project names as an approver, and a
    project may name several. A bot login can never be one, or something a team run posts could pass
    a gate. No approver means no gate passes.

    How:
    1. read the variable, with "" as the default, so an unset variable gives an empty set;
    2. split it on commas and strip the spaces around each piece;
    3. skip empty pieces, so "a,,b ," and " , ," are fine;
    4. raise ValueError naming the variable and the login if a piece ends in [bot];
    5. return the rest as a frozenset (order does not matter, and it cannot be changed later).
    """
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


def generic_dir() -> Path | None:
    """Where the generic rules are, or None (the caller says what to set).

    In order: VIDHI_RULES_DIR (tests, or a maintainer trying a rules change); the plugin's own
    rules/ folder from CLAUDE_PLUGIN_ROOT (set for hooks); the copy built into the package (the
    wheel bundles rules/ as vidhi/_rules, see pyproject.toml), which a Bash call inside a skill
    uses, since Claude Code may not set CLAUDE_PLUGIN_ROOT there; and in a development checkout,
    where the package is installed in place without that copy, the repository's own rules/.
    All of them hold the same files for one version.
    """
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


def environment() -> Mapping[str, str]:
    """The whole process environment, for code that passes it on (a child process's environment,
    or a check of several variables at once). Everything else asks for one named value above."""
    return os.environ


def set_default(name: str, value: str) -> None:
    """Set an environment variable for this process and its children, unless it is already set.

    Used where a workflow hands a value over under one name and the project's settings expect it
    under another.
    """
    os.environ.setdefault(name, value)


def transcripts_folder() -> Path:
    """The folder transcripts are saved in: VIDHI_TRANSCRIPTS_DIR if set, else the default
    (~/.vidhi/transcripts)."""
    chosen = os.environ.get(FOLDER_VARIABLE)
    return Path(chosen) if chosen else DEFAULT_FOLDER
