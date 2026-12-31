"""This computer as the guided setup sees it: its programs, user variables and `vidhi` command."""

import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import webbrowser
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Protocol

from vidhi.core.guided_setup import version_of

ARCHIVE = "https://github.com/rsoman/vidhi-ai/archive/refs/tags"


class Computer(Protocol):
    """What setup reads and changes on the computer."""

    system: str

    def version(self, tool: str) -> str | None:
        """The program's version, or None when it is not installed."""
        ...

    def succeeds(self, command: tuple[str, ...]) -> bool:
        """Whether a command ends well. Its output is not shown."""
        ...

    def output(self, command: tuple[str, ...]) -> str | None:
        """What a command printed, or None when it failed."""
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

    def key_path(self, app_id: int) -> Path:
        """Where the key file of an App is kept."""
        ...

    def save_key(self, app_id: int, pem: str) -> Path:
        """Save an App's key so only the owner can read it, and say where."""
        ...

    def open_page(self, url: str) -> bool:
        """Open a page in the browser. False when there is none to open it."""
        ...

    def has_launcher(self) -> bool:
        """Whether the `vidhi` command file is there."""
        ...

    def write_launcher(self, version: str) -> str:
        """Write the `vidhi` command file and say where."""
        ...


class BaseComputer(ABC):
    """What every real computer does the same way. home and system are passed in so tests can
    use a temporary folder."""

    launcher_name = "vidhi"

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
        return self.output(command) is not None

    def output(self, command: tuple[str, ...]) -> str | None:
        """Run a command and keep what it printed."""
        path = shutil.which(command[0])
        return None if path is None else self._output((path, *command[1:]))

    def run_in_terminal(self, command: tuple[str, ...]) -> None:
        """Run a command with the owner's own terminal."""
        path = shutil.which(command[0])
        if path:
            subprocess.run([path, *command[1:]], check=False)  # noqa: S603 (fixed commands)

    def variable(self, name: str) -> str:
        """The saved value, even when this terminal started before it was saved."""
        return self._saved(name) or os.environ.get(name, "")

    @abstractmethod
    def set_variable(self, name: str, value: str) -> None:
        """Save a value for the user, so every new terminal gets it."""

    def key_path(self, app_id: int) -> Path:
        """A file named after the App in .vidhi in the home folder."""
        return self.home / ".vidhi" / f"agent-app-{app_id}.pem"

    def save_key(self, app_id: int, pem: str) -> Path:
        """Write the key, readable by the owner only. Another key is never overwritten. On
        Windows the home folder's own permissions protect it."""
        path = self.key_path(app_id)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            if path.read_text(encoding="utf-8") == pem:
                return path
            raise OSError(f"{path} already holds another key") from None
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as file:
            file.write(pem)
        return path

    def open_page(self, url: str) -> bool:
        """Open the page in the owner's browser."""
        try:
            return webbrowser.open(url)
        except webbrowser.Error:
            return False

    def has_launcher(self) -> bool:
        """Whether the command file exists."""
        return self._launcher().is_file()

    def write_launcher(self, version: str) -> str:
        """A small file that runs the harness at the computer's version, or at this one."""
        path = self._launcher()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self._launcher_text(version), encoding="utf-8", newline="")
        path.chmod(0o755)
        # Puts the folder on the PATH of new terminals, when it is not there yet.
        uv = shutil.which("uv")
        if uv:
            self._output((uv, "tool", "update-shell"))
        return f"Wrote {path}."

    @abstractmethod
    def _saved(self, name: str) -> str:
        """The value kept for the user, or ""."""

    @abstractmethod
    def _launcher_text(self, version: str) -> str:
        """What goes in the command file."""

    def _launcher(self) -> Path:
        """Where the command file goes: the folder uv puts programs in."""
        return self.home / ".local" / "bin" / self.launcher_name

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


class WindowsComputer(BaseComputer):
    """Windows: values in the user's registry, and a .cmd command file."""

    launcher_name = "vidhi.cmd"

    def set_variable(self, name: str, value: str) -> None:
        """Save with setx."""
        if self._output(("setx", name, value)) is None:
            raise OSError(f"setx could not save {name}")

    def _saved(self, name: str) -> str:
        """The user's value in the registry."""
        # reg prints in the console's own code page.
        encoding = "oem" if sys.platform == "win32" else "utf-8"
        printed = self._output(("reg", "query", r"HKCU\Environment", "/v", name), encoding)
        found = re.search(rf"{name}\s+REG_\w+\s+(.*)", printed or "")
        return found.group(1).strip() if found else ""

    def _launcher_text(self, version: str) -> str:
        """A batch file."""
        return (
            "@echo off\r\nsetlocal\r\n"
            f'if "%VIDHI_VERSION%"=="" set "VIDHI_VERSION={version}"\r\n'
            f'uvx --from "{ARCHIVE}/v%VIDHI_VERSION%.tar.gz" %*\r\n'
        )


class PosixComputer(BaseComputer):
    """macOS and Linux: export lines in the shell's profile, and a shell script."""

    def set_variable(self, name: str, value: str) -> None:
        """Save as an export line in the shell's profile."""
        if os.environ.get("SHELL", "").endswith("fish"):
            raise OSError(f"your shell is fish: run `set -Ux {name} {shlex.quote(value)}` yourself")
        profile = self._profile()
        text = _read(profile) if profile.is_file() else ""
        kept = [line for line in text.splitlines() if not line.startswith(f"export {name}=")]
        kept.append(f"export {name}={shlex.quote(value)}")
        profile.write_text("\n".join(kept) + "\n", encoding="utf-8", errors="surrogateescape")

    def _saved(self, name: str) -> str:
        """The value of the profile's export line."""
        # A value such as "$HOME/team.pem" is filled in as the shell would.
        return os.path.expandvars(self._profile_values().get(name, ""))

    def _launcher_text(self, version: str) -> str:
        """A shell script."""
        return (
            f'#!/bin/sh\nexec uvx --from "{ARCHIVE}/v${{VIDHI_VERSION:-{version}}}.tar.gz" "$@"\n'
        )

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


def this_computer(*, home: Path | None = None, system: str | None = None) -> BaseComputer:
    """The computer setup is running on."""
    system = system or platform.system()
    kind = WindowsComputer if system == "Windows" else PosixComputer
    return kind(home=home, system=system)


def _read(path: Path) -> str:
    """A profile's text. Bytes that are not UTF-8 are kept as they are."""
    return path.read_text(encoding="utf-8", errors="surrogateescape")
