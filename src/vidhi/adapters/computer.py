"""This computer as the guided setup sees it: its programs, user variables and `vidhi` command."""

import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Protocol

from vidhi.core.guided_setup import version_of

ARCHIVE = "https://github.com/rsoman/vidhi-ai/archive/refs/tags"
WINDOWS = "Windows"


class Computer(Protocol):
    """What setup reads and changes on the computer. ThisComputer in real use, a fake in tests."""

    system: str

    def version(self, tool: str) -> str | None:
        """The program's version, or None when it is not installed."""
        ...

    def succeeds(self, command: tuple[str, ...]) -> bool:
        """Whether a command ends well. Its output is not shown."""
        ...

    def run_in_terminal(self, command: tuple[str, ...]) -> None:
        """Run a command the owner types into, such as a sign-in."""
        ...

    def variable(self, name: str) -> str:
        """The value saved for the user, or ""."""
        ...

    def set_variable(self, name: str, value: str) -> None:
        """Save a value for the user, so every new terminal gets it."""
        ...

    def has_launcher(self) -> bool:
        """Whether the `vidhi` command file is there."""
        ...

    def write_launcher(self, version: str) -> str:
        """Write the `vidhi` command file and say where."""
        ...


class ThisComputer:
    """The real computer. home and system are passed in so tests can use a temporary folder."""

    def __init__(self, *, home: Path | None = None, system: str | None = None) -> None:
        """Remember where the user's files are."""
        self.home = home or Path.home()
        self.system = system or platform.system()

    def version(self, tool: str) -> str | None:
        """Ask the program for its version."""
        path = shutil.which(tool)
        if path is None:
            return None
        printed = self._output((path, "--version"))
        return None if printed is None else version_of(printed)

    def succeeds(self, command: tuple[str, ...]) -> bool:
        """Run a command quietly."""
        path = shutil.which(command[0])
        return path is not None and self._output((path, *command[1:])) is not None

    def run_in_terminal(self, command: tuple[str, ...]) -> None:
        """Run a command with the owner's own terminal."""
        path = shutil.which(command[0])
        if path:
            subprocess.run([path, *command[1:]], check=False)  # noqa: S603 (fixed commands)

    def variable(self, name: str) -> str:
        """The saved value, even when this terminal started before it was saved."""
        if self.system == WINDOWS:
            saved = self._registry(name)
        else:
            # A value such as "$HOME/team.pem" is filled in as the shell would.
            saved = os.path.expandvars(self._profile_values().get(name, ""))
        return saved or os.environ.get(name, "")

    def set_variable(self, name: str, value: str) -> None:
        """Save with setx on Windows, else as an export line in the shell's profile."""
        if self.system == WINDOWS:
            if self._output(("setx", name, value)) is None:
                raise OSError(f"setx could not save {name}")
            return
        if os.environ.get("SHELL", "").endswith("fish"):
            raise OSError(f"your shell is fish: run `set -Ux {name} {shlex.quote(value)}` yourself")
        profile = self._profile()
        text = _read(profile) if profile.is_file() else ""
        kept = [line for line in text.splitlines() if not line.startswith(f"export {name}=")]
        kept.append(f"export {name}={shlex.quote(value)}")
        profile.write_text("\n".join(kept) + "\n", encoding="utf-8", errors="surrogateescape")

    def has_launcher(self) -> bool:
        """Whether the command file exists."""
        return self._launcher().is_file()

    def write_launcher(self, version: str) -> str:
        """A small file that runs the harness at the computer's version, or at this one."""
        path = self._launcher()
        path.parent.mkdir(parents=True, exist_ok=True)
        if self.system == WINDOWS:
            text = (
                "@echo off\r\nsetlocal\r\n"
                f'if "%VIDHI_VERSION%"=="" set "VIDHI_VERSION={version}"\r\n'
                f'uvx --from "{ARCHIVE}/v%VIDHI_VERSION%.tar.gz" %*\r\n'
            )
        else:
            text = (
                "#!/bin/sh\n"
                f'exec uvx --from "{ARCHIVE}/v${{VIDHI_VERSION:-{version}}}.tar.gz" "$@"\n'
            )
        path.write_text(text, encoding="utf-8", newline="")
        path.chmod(0o755)
        # Puts the folder on the PATH of new terminals, when it is not there yet.
        uv = shutil.which("uv")
        if uv:
            self._output((uv, "tool", "update-shell"))
        return f"Wrote {path}."

    def _launcher(self) -> Path:
        """Where the command file goes: the folder uv puts programs in."""
        name = "vidhi.cmd" if self.system == WINDOWS else "vidhi"
        return self.home / ".local" / "bin" / name

    def _profile(self) -> Path:
        """The file the user's shell reads when it starts."""
        shell = os.environ.get("SHELL", "")
        if shell.endswith("zsh"):
            return self.home / ".zshrc"
        if not shell.endswith("bash"):
            return self.home / ".profile"
        # A terminal on macOS reads .bash_profile, not .bashrc.
        return self.home / (".bash_profile" if self.system == "Darwin" else ".bashrc")

    def _profile_values(self) -> dict[str, str]:
        """The values of the profile's export lines."""
        profile = self._profile()
        if not profile.is_file():
            return {}
        values: dict[str, str] = {}
        for line in _read(profile).splitlines():
            found = re.match(r"export (\w+)=(.*)$", line)
            if found:
                try:
                    parts = shlex.split(found.group(2))
                except ValueError:
                    continue
                values[found.group(1)] = parts[0] if parts else ""
        return values

    def _registry(self, name: str) -> str:
        """The user's saved value in the Windows registry."""
        # reg prints in the console's own code page.
        encoding = "oem" if sys.platform == "win32" else "utf-8"
        printed = self._output(("reg", "query", r"HKCU\Environment", "/v", name), encoding)
        found = re.search(rf"{name}\s+REG_\w+\s+(.*)", printed or "")
        return found.group(1).strip() if found else ""

    def _output(self, command: tuple[str, ...], encoding: str = "utf-8") -> str | None:
        """What a command printed, or None when it failed or could not start."""
        try:
            result = subprocess.run(  # noqa: S603 (fixed commands, values as arguments)
                command,
                capture_output=True,
                text=True,
                encoding=encoding,
                errors="replace",
                check=False,
                timeout=60,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        return result.stdout + result.stderr if result.returncode == 0 else None


def _read(path: Path) -> str:
    """A profile's text. Bytes that are not UTF-8 are kept as they are."""
    return path.read_text(encoding="utf-8", errors="surrogateescape")
