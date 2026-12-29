"""Starts Claude Code for a step outside the team's container, with its commands sent inside."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.box_install import copy_plugin
from vidhi.adapters.claude_cli import ClaudeOutput, run_claude_process
from vidhi.core.constants import AGENT_TOKEN_VARIABLE, SETTINGS_VARIABLE
from vidhi.services.box_guard import BOX_VARIABLE, GUARD_STOPPED
from vidhi.services.box_watch import Limits, trouble, watched
from vidhi.services.team_box import BoxError, TeamBox

# Ways into GitHub, which Claude Code does not get, and a folder of the owner's sign-in.
NOT_FOR_CLAUDE = (
    "GH_TOKEN",
    "GITHUB_TOKEN",
    AGENT_TOKEN_VARIABLE,
    "VIDHI_AGENT_KEY",
    "VIDHI_AGENT_KEY_FILE",
    "CLAUDE_CONFIG_DIR",
)
TOLD_SETTINGS = (
    "This step's project settings are the files in {where}. Read those, not the ones in the "
    "project folder."
)
TOLD_TEMP = (
    "Your commands run in a container. Its temporary folder is {where}; put temporary files "
    "there, also those your file tools write."
)


@dataclass(frozen=True)
class Asked:
    """What one run of Claude was asked to do, and the folders prepared for it."""

    command: list[str]
    env: dict[str, str]
    timeout_s: float | None
    # Claude Code's own folders, which the container does not see.
    private: Path
    instructions: str


def run_claude(team: TeamBox, asked: Asked, limits: Limits, said: list[ClaudeOutput]) -> None:
    """Run Claude Code outside, in the clone, while the container is watched. What it printed is
    added to said, also when the container turns out to be unusable."""
    with watched(team, limits) as watch:
        output = run_claude_process(
            _claude_words(team, asked),
            _claude_env(team, asked),
            timeout_s=asked.timeout_s,
            cwd=team.setup.work,
            stop=watch.stop,
        )
    said.append(output)
    reason = watch.reason or ("" if output.timed_out else trouble(team, limits))
    if not reason and _stopped_by_a_hook(output.stdout):
        reason = GUARD_STOPPED
    if reason:
        raise BoxError(reason)


def check_claude(
    command: list[str], env: dict[str, str], plugin: Path, folder: Path, timeout_s: float
) -> str:
    """Run a command of Claude that does no work, in an empty folder, with its own copy of the
    plugin, no way into GitHub and nothing of the project. Gives what it printed."""
    private = folder / "claude"
    empty = private / "empty"
    for each in (private / "home", private / "tmp", empty):
        each.mkdir(parents=True)
    copy_plugin(plugin, private / "plugin")
    words = _locked(command, private / "plugin")
    return run_claude_process(words, _own_env(env, private), timeout_s=timeout_s, cwd=empty).stdout


def _stopped_by_a_hook(printed: str) -> bool:
    """Whether Claude Code ended because a hook it must have could not run. It still calls such a
    run a success."""
    for line in reversed(printed.splitlines()):
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if isinstance(message, dict) and cast(dict[str, Any], message).get("type") == "result":
            return cast(dict[str, Any], message).get("terminal_reason") == "hook_stopped"
    return False


def _own_env(env: dict[str, str], private: Path) -> dict[str, str]:
    """The run's settings for Claude Code outside: its sign-in, its own folders, no way into
    GitHub, and nothing of the project read by git or uv."""
    own = {name: text for name, text in env.items() if name not in NOT_FOR_CLAUDE}
    own["HOME"] = str(private / "home")
    own["TMPDIR"] = str(private / "tmp")
    # Not a repository, so that Git outside never reads the settings the team writes.
    own["GIT_DIR"] = str(private / "no-repository")
    # Nothing the harness starts takes its Python or its packages from the project's files.
    own["UV_NO_CONFIG"] = own["UV_NO_PROJECT"] = "1"
    return own


def _claude_env(team: TeamBox, asked: Asked) -> dict[str, str]:
    """What Claude Code gets during a step: also where its commands and files go."""
    env = _own_env(asked.env, asked.private)
    env["CLAUDE_CODE_SHELL_PREFIX"] = str(team.wrapper)
    env[BOX_VARIABLE] = str(team.box)
    env["CLAUDE_CODE_TMPDIR"] = str(team.setup.claude_temp)
    env[SETTINGS_VARIABLE] = str(team.folder / "default")
    return env


def _locked(command: list[str], plugin: Path) -> list[str]:
    """Claude's command line, loading the harness's copy of the plugin and no settings or tool
    servers of the project."""
    words = list(command)
    if "--plugin-dir" in words[:-1]:
        words[words.index("--plugin-dir") + 1] = str(plugin)
    words += ["--setting-sources", ""]
    if "--strict-mcp-config" not in words:
        words.append("--strict-mcp-config")
    return words


def _claude_words(team: TeamBox, asked: Asked) -> list[str]:
    """Claude's command line for a step. It loads the plugin the container sees and is told
    where the step's settings and temporary folder are."""
    told = [asked.instructions] if asked.instructions else []
    told.append(TOLD_SETTINGS.format(where=team.folder / "default" / ".harness"))
    told.append(TOLD_TEMP.format(where=team.setup.temp))
    words = _locked(asked.command, team.folder / "plugin")
    return [*words, "--append-system-prompt", "\n\n".join(told)]
