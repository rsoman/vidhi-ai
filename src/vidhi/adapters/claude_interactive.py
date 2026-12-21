"""Running Claude Code interactively, in the owner's own terminal, for the one step that talks.

Why a module of its own: every other step runs Claude Code headless (`claude -p`, in
claude_cli), which reads no answers. The issue interview needs the owner's answers, so it starts
Claude Code without `-p` and lets it use the terminal it was started from. The environment is the
same locked-down one as every team run (claude_cli.minimal_env), built by the caller.
"""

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
    """The command line that opens Claude Code in the terminal with prompt as its first message.

    Why no `-p` and no output format: those make Claude Code headless, print JSON and end after
    one answer. A prompt given as the only argument opens the normal session, which sends the
    prompt first and then waits for the owner. plugin_dir points Claude Code at a plugin checkout
    instead of the installed plugin.
    """
    command = ["claude", prompt, "--model", model, "--settings", team_settings()]
    if plugin_dir is not None:
        command += ["--plugin-dir", str(plugin_dir)]
    return command


def run_claude_interactive(command: list[str], env: dict[str, str]) -> int | None:
    """Run Claude Code with exactly env, in this terminal, and return its exit code.

    How: no output is captured, so Claude Code reads the owner's keys and draws on the owner's
    screen as if the owner had started it. A missing `claude` program returns None instead of a
    traceback, so the step can say what to install.
    """
    try:
        completed = subprocess.run(command, env=env, check=False)  # noqa: S603 (fixed command, no shell)
    except FileNotFoundError:
        return None
    return completed.returncode
