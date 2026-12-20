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
    environment. The output is read as UTF-8 with bad bytes replaced: it is thrown away, but
    reading it with the Windows code page could crash on what a test prints, failing the step.
    """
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
