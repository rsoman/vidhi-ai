"""Gets the harness ready, before the team's container starts, for use inside it."""

import os
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

from vidhi.adapters import launcher
from vidhi.adapters.git import run_git

# The Python the harness runs on inside: fetched for it, so no image needs to hold one.
PYTHON = "3.12"
# Stands in for uvx inside the container, where nothing is downloaded to run a command.
STAND_IN = "#!{python} -I\nfrom vidhi.cli.box_uvx import main\n\nmain()\n"


# What a folder that is not a git checkout may hold beside the plugin's own files.
LEFT_OUT = (".git", ".env*", ".venv", "node_modules", "__pycache__", ".*_cache")


class InstallError(Exception):
    """The harness could not be made ready; the message says which step failed and why."""


def install_harness(plugin: Path, folder: Path, data: Path, version: str) -> Path:
    """Install the harness under folder, with its own Python, and build the guard's program in the
    plugin's data folder. Returns the folder of the stand-in commands. Both folders must be seen
    in the container at these same paths.
    """
    env = {"UV_PYTHON_INSTALL_DIR": str(folder / "python")}
    env["UV_PYTHON_PREFERENCE"] = "only-managed"
    # The harness's own folder may be the project's, whose uv settings must not count.
    env["UV_NO_CONFIG"] = "1"

    def run(command: Sequence[str]) -> tuple[int, str]:
        """Run uv so that it uses the harness's own Python."""
        words = [
            "env",
            "-C",
            str(folder),
            *(f"{name}={value}" for name, value in env.items()),
            *command,
        ]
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


def copy_plugin(source: Path, copy: Path) -> None:
    """A copy of the plugin for the container to read: in a git checkout the files git keeps,
    otherwise everything but the usual private and built ones."""
    try:
        names = run_git(source, "ls-files", "-z").split("\0") if (source / ".git").exists() else []
    except subprocess.CalledProcessError as error:
        raise InstallError(f"The plugin's files could not be listed: {error.stderr}") from None
    if not names:
        shutil.copytree(source, copy, ignore=shutil.ignore_patterns(*LEFT_OUT))
        return
    for name in filter(None, names):
        (copy / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, copy / name, follow_symlinks=False)


def _must(run: launcher.Runner, command: list[str]) -> None:
    """Run one uv command, or raise with its output."""
    code, output = run(command)
    if code != 0:
        raise InstallError(f"{' '.join(command[:3])} failed (exit {code}): {output.strip()}")
