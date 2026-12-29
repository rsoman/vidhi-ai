"""Starts the container a team step runs in, and runs Claude Code inside it."""

import os
import shutil
import tempfile
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from vidhi.adapters import docker
from vidhi.adapters.box_install import copy_plugin, install_harness
from vidhi.adapters.claude_cli import ClaudeOutput, run_claude_process
from vidhi.adapters.door import Allowed, Reach, open_door
from vidhi.adapters.processes import endings_raise
from vidhi.core.base_list import team_settings
from vidhi.core.box_commands import BoxAnswer, BoxCall
from vidhi.core.box_env import PROXY_NAMES, box_env
from vidhi.core.claude_sign_in import Kind
from vidhi.core.constants import GUARD_SIGN_VARIABLE, SETTINGS_VARIABLE
from vidhi.core.run_record import vidhi_version

PORT = 8765
# How long the way to the proxy may take to open inside the container.
READY_SECONDS = 30
# Puts the stand-in commands and Claude Code first on the image's own path.
ON_PATH = 'PATH="$0:$PATH"; export PATH; exec "$@"'


class BoxError(Exception):
    """The container could not be started, so the step must not run."""


@dataclass(frozen=True)
class BoxSetup:
    """What one step's container is made from and may reach."""

    image: str
    # The team's own clone.
    work: Path
    # The harness's plugin folder and the Claude Code program, both only read inside.
    plugin: Path
    claude: Path
    sites: tuple[str, ...]
    kind: Kind
    secret: str = field(repr=False)
    commands: Callable[[BoxCall], BoxAnswer] | None = None
    # The default branch's instructions for Claude, which reads none from the team's clone.
    instructions: str = ""
    # A folder with the default branch's harness settings, read instead of the team's clone's.
    settings: Path | None = None


@dataclass(frozen=True)
class TeamBox:
    """A running container, which starts Claude the same way the plain call does."""

    name: str
    folder: Path
    setup: BoxSetup

    def __call__(
        self, command: list[str], env: dict[str, str], *, timeout_s: float | None = None
    ) -> ClaudeOutput:
        """Run Claude Code in the container with what of env may go in. A run past its time ends
        the container, so that nothing goes on working in it."""
        inside = box_env(env, kind=self.setup.kind, port=PORT, socket=str(_socket(self.folder)))
        inside["CLAUDE_PLUGIN_ROOT"] = str(self.folder / "plugin")
        sign = self.folder / "sign" / "guard-was-called"
        inside[GUARD_SIGN_VARIABLE] = str(sign)
        _remove(sign)
        if self.setup.settings:
            inside[SETTINGS_VARIABLE] = str(self.folder / "default")
        program = str(self.folder / "cli" / "claude")
        words = ["sh", "-c", ON_PATH, str(self.folder / "bin"), program, *self._args(command)]
        full = docker.exec_command(self.name, str(self.setup.work), inside, words)
        output = run_claude_process(full, dict(os.environ), timeout_s=timeout_s)
        if output.timed_out:
            docker.remove(self.name)
        # Only the fact that the guard ran is taken out, never a file the team made.
        outside = env.get(GUARD_SIGN_VARIABLE)
        if outside and sign.is_file():
            Path(outside).touch()
        return output

    def _args(self, command: list[str]) -> list[str]:
        """Claude's arguments with the files they name as the container sees them. It is told to
        read no other settings, which the team could write."""
        args = command[1:]
        for name, path in (("--settings", "settings.json"), ("--plugin-dir", "plugin")):
            if name in args[:-1]:
                args[args.index(name) + 1] = str(self.folder / path)
        if self.setup.instructions:
            args += ["--append-system-prompt", self.setup.instructions]
        return [*args, "--setting-sources", ""]


@contextmanager
def open_box(setup: BoxSetup, reach: Reach | None = None) -> Generator[TeamBox]:
    """Start the proxy and the container for one step, and remove both afterwards, also when the
    harness is asked to end."""
    # A short folder, because a socket's path may not be long.
    folder = Path(tempfile.mkdtemp(prefix="vidhi")).resolve()
    try:
        with endings_raise():
            _prepare(setup, folder)
            allowed = Allowed(setup.sites, setup.kind, setup.secret, setup.commands)
            with open_door(_socket(folder), allowed, reach):
                name = docker.keep(_box(setup, folder))
                if not name:
                    raise BoxError(f"The team's container could not be started: {setup.image}")
                try:
                    _open_way(name, folder)
                    yield TeamBox(name, folder, setup)
                finally:
                    docker.remove(name)
    finally:
        _clear(folder)


def _socket(folder: Path) -> Path:
    """The proxy's socket file."""
    return folder / "door" / "s"


def _data(folder: Path) -> Path:
    """The plugin's data folder in the container's home, where the guard's program is."""
    return folder / "home" / ".claude" / "plugins" / "data" / "vidhi-inline"


def _prepare(setup: BoxSetup, folder: Path) -> None:
    """Put everything the container reads into the step's folder."""
    for name in ("home", "door", "sign", "cli", "managed"):
        (folder / name).mkdir()
    copy_plugin(setup.plugin, folder / "plugin")
    shutil.copy2(setup.claude.resolve(), folder / "cli" / "claude")
    shutil.copyfile(team_settings(), folder / "settings.json")
    if setup.settings:
        shutil.copytree(setup.settings, folder / "default")
    install_harness(folder / "plugin", folder, _data(folder), vidhi_version())


def _box(setup: BoxSetup, folder: Path) -> docker.Box:
    """The container's image, user and folders, each at the same path as outside."""
    home = folder / "home"
    written = [setup.work.resolve(), home, folder / "door", folder / "sign"]
    # A folder that is mounted cannot be moved aside and replaced, so each one above the
    # guard's program is mounted too.
    written += [_data(folder).parents[2], _data(folder).parents[1], _data(folder).parent]
    names = ("python", "harness", "bin", "plugin", "cli", "settings.json")
    read = [folder / name for name in names] + [_data(folder)]
    read += [folder / "default"] if setup.settings else []
    folders = tuple((path, str(path)) for path in written)
    folders += tuple((path, f"{path}:ro") for path in read)
    # Settings found here outrank all others, so the team must not be able to make any.
    folders += ((folder / "managed", "/etc/claude-code:ro"),)
    user = f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else ""
    empty = tuple((name, "") for name in PROXY_NAMES)
    return docker.Box(setup.image, (), folders, str(setup.work), str(home), user, env=empty)


def _remove(path: Path) -> None:
    """Remove what is at the path, whatever the team made of it."""
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def _clear(folder: Path) -> None:
    """Remove the step's folder, also what the team made unreadable."""
    for root, folders, _ in os.walk(folder):
        for name in folders:
            path = Path(root) / name
            if not path.is_symlink():
                path.chmod(0o700)
    shutil.rmtree(folder, ignore_errors=True)


def _open_way(name: str, folder: Path) -> None:
    """Start the local address for the proxy inside the container and wait until it answers."""
    python = str(folder / "harness" / "bin" / "python")
    forward = [python, "-m", "vidhi.adapters.box_forward", str(PORT), str(_socket(folder))]
    look = f"import socket; socket.create_connection(('127.0.0.1', {PORT}), 1).close()"
    if not docker.start_in(name, forward):
        raise BoxError("The way to the proxy could not be started in the container.")
    deadline = time.monotonic() + READY_SECONDS
    while not docker.succeeds_in(name, (python, "-c", look), READY_SECONDS):
        if time.monotonic() >= deadline:
            raise BoxError("The way to the proxy did not open: the image must use glibc, not musl.")
        time.sleep(0.2)
