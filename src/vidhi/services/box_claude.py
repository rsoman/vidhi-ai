"""Starts Claude Code for a step outside the team's container, with its commands sent inside."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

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


def _claude_env(team: TeamBox, asked: Asked) -> dict[str, str]:
    """What Claude Code gets: the run's settings and sign-in, no way into GitHub, and where its
    commands and files go."""
    env = {name: text for name, text in asked.env.items() if name not in NOT_FOR_CLAUDE}
    env["CLAUDE_CODE_SHELL_PREFIX"] = str(team.wrapper)
    env[BOX_VARIABLE] = str(team.box)
    env["HOME"] = str(asked.private / "home")
    env["TMPDIR"] = str(asked.private / "tmp")
    env["CLAUDE_CODE_TMPDIR"] = str(team.setup.claude_temp)
    # Not a repository, so that Git outside never reads the settings the team writes.
    env["GIT_DIR"] = str(asked.private / "no-repository")
    # Nothing the harness starts takes its Python or its packages from the clone's files.
    env["UV_NO_CONFIG"] = env["UV_NO_PROJECT"] = "1"
    env[SETTINGS_VARIABLE] = str(team.folder / "default")
    return env


def _claude_words(team: TeamBox, asked: Asked) -> list[str]:
    """Claude's command line. It loads the plugin the container sees, reads no settings of the
    clone, and is told where the step's settings and temporary folder are."""
    words = list(asked.command)
    if "--plugin-dir" in words[:-1]:
        words[words.index("--plugin-dir") + 1] = str(team.folder / "plugin")
    told = [asked.instructions] if asked.instructions else []
    told.append(TOLD_SETTINGS.format(where=team.folder / "default" / ".harness"))
    told.append(TOLD_TEMP.format(where=team.setup.temp))
    words += ["--append-system-prompt", "\n\n".join(told), "--setting-sources", ""]
    if "--strict-mcp-config" not in words:
        words.append("--strict-mcp-config")
    return words
