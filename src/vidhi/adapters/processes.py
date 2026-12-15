"""Runs the owner's own commands, such as the project's test runner, as child processes.

Why an adapter: services decide which command to run and what its result means; starting a
process is talking to the operating system, which only adapters do.
"""

import subprocess
from collections.abc import Mapping
from pathlib import Path


def run_command(command: list[str], *, cwd: Path, env: Mapping[str, str] | None = None) -> int:
    """Run the command in cwd without a shell, with its output captured and thrown away; return
    its exit code.

    The arguments go as a list, so paths with spaces are safe. env None means this process's own
    environment.
    """
    result = subprocess.run(  # noqa: S603 (the owner's command from the settings, no shell)
        command,
        cwd=cwd,
        env=None if env is None else dict(env),
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode
