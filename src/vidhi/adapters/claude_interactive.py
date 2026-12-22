"""Runs Claude Code in the owner's terminal, for the one step that asks the owner questions."""

import subprocess
from collections.abc import Callable
from pathlib import Path

from vidhi.core.base_list import team_settings

# Runs a command line with an environment in the owner's terminal and returns its exit code, or
# None when Claude Code is not installed. Tests pass a fake.
InteractiveClaude = Callable[[list[str], dict[str, str]], int | None]


def claude_interactive_command(
    prompt: str, *, model: str, plugin_dir: Path | None = None
) -> list[str]:
    """The command that opens Claude Code in the terminal with a first message."""
    # No -p here: that would end after one answer instead of waiting for the owner.
    command = ["claude", prompt, "--model", model, "--settings", team_settings()]
    if plugin_dir is not None:
        command += ["--plugin-dir", str(plugin_dir)]
    return command


def run_claude_interactive(command: list[str], env: dict[str, str]) -> int | None:
    """Run Claude Code in this terminal and return its exit code, or None if it is not installed."""
    try:
        completed = subprocess.run(command, env=env, check=False)  # noqa: S603 (fixed command, no shell)
    except FileNotFoundError:
        return None
    return completed.returncode
