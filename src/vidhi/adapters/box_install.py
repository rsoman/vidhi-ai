"""Gets the harness ready, before the team's container starts, for use inside it."""

import os
from collections.abc import Sequence
from pathlib import Path

from vidhi.adapters import launcher

# The Python the harness runs on inside: fetched for it, so no image needs to hold one.
PYTHON = "3.12"
# Stands in for uvx inside the container, where nothing is downloaded to run a command.
STAND_IN = "#!{python}\nfrom vidhi.cli.box_uvx import main\n\nmain()\n"


class InstallError(Exception):
    """The harness could not be made ready; the message says which step failed and why."""


def install_harness(plugin: Path, folder: Path, data: Path, version: str) -> Path:
    """Install the harness under folder, with its own Python, and build the guard's program in the
    plugin's data folder. Returns the folder of the stand-in commands. Both folders must be seen
    in the container at these same paths.
    """
    env = {"UV_PYTHON_INSTALL_DIR": str(folder / "python")}
    env["UV_PYTHON_PREFERENCE"] = "only-managed"

    def run(command: Sequence[str]) -> tuple[int, str]:
        """Run uv so that it uses the harness's own Python."""
        words = ["env", *(f"{name}={value}" for name, value in env.items()), *command]
        return launcher.run_command(words)

    venv = folder / "harness"
    _must(run, ["uv", "venv", "--quiet", "--python", PYTHON, str(venv)])
    python = venv / "bin" / "python"
    _must(run, ["uv", "pip", "install", "--quiet", "--python", str(python), str(plugin)])
    try:
        launcher.ensure_launcher(plugin, data, version, run=run, windows=os.name == "nt")
    except launcher.LauncherError as error:
        raise InstallError(str(error)) from None
    commands = folder / "bin"
    commands.mkdir()
    stand_in = commands / "uvx"
    stand_in.write_text(STAND_IN.format(python=python), encoding="utf-8")
    stand_in.chmod(0o755)
    return commands


def _must(run: launcher.Runner, command: list[str]) -> None:
    """Run one uv command, or raise with its output."""
    code, output = run(command)
    if code != 0:
        raise InstallError(f"{' '.join(command[:3])} failed (exit {code}): {output.strip()}")
