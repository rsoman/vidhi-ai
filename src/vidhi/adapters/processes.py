"""Runs the owner's own commands, such as the project's test runner."""

import subprocess
from collections.abc import Mapping
from pathlib import Path


def run_command(command: list[str], *, cwd: Path, env: Mapping[str, str] | None = None) -> int:
    """Run a command, throw away its output and return its exit code."""
    result = subprocess.run(  # noqa: S603 (the owner's command from the settings, no shell)
        command,
        cwd=cwd,
        env=None if env is None else dict(env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return result.returncode


def run_captured(command: list[str], *, cwd: Path) -> tuple[int, str]:
    """Run a command and return its exit code and everything it printed."""
    try:
        result = subprocess.run(  # noqa: S603 (a fixed command, values only as arguments)
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as error:
        return 1, f"{command[0]} could not be started: {error}"
    return result.returncode, (result.stdout + result.stderr).strip()
