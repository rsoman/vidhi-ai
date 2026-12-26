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
from vidhi.adapters.box_install import install_harness
from vidhi.adapters.claude_cli import ClaudeOutput, run_claude_process
from vidhi.adapters.door import Allowed, Reach, open_door
from vidhi.core.box_commands import BoxAnswer, BoxCall
from vidhi.core.box_env import box_env
from vidhi.core.claude_sign_in import Kind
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


@dataclass(frozen=True)
class TeamBox:
    """A running container, which starts Claude the same way the plain call does."""

    name: str
    folder: Path
    setup: BoxSetup

    def __call__(
        self, command: list[str], env: dict[str, str], *, timeout_s: float | None = None
    ) -> ClaudeOutput:
        """Run Claude Code in the container with what of env may go in."""
        inside = box_env(env, kind=self.setup.kind, port=PORT, socket=str(_socket(self.folder)))
        inside["CLAUDE_PLUGIN_ROOT"] = str(self.setup.plugin)
        program = str(self.setup.claude.resolve())
        words = ["sh", "-c", ON_PATH, str(self.folder / "bin"), program, *command[1:]]
        full = docker.exec_command(self.name, str(self.setup.work), inside, words)
        return run_claude_process(full, dict(os.environ), timeout_s=timeout_s)


@contextmanager
def open_box(setup: BoxSetup, reach: Reach | None = None) -> Generator[TeamBox]:
    """Start the proxy and the container for one step, and remove both afterwards."""
    # A short folder, because a socket's path may not be long.
    folder = Path(tempfile.mkdtemp(prefix="vidhi"))
    try:
        for name in ("home", "door"):
            (folder / name).mkdir()
        data = folder / "home" / ".claude" / "plugins" / "data" / "vidhi-inline"
        install_harness(setup.plugin, folder, data, vidhi_version())
        allowed = Allowed(setup.sites, setup.kind, setup.secret, setup.commands)
        with open_door(_socket(folder), allowed, reach):
            name = docker.keep(_box(setup, folder, data))
            if not name:
                raise BoxError(f"The team's container could not be started from {setup.image}.")
            try:
                _open_way(name, folder)
                yield TeamBox(name, folder, setup)
            finally:
                docker.remove(name)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _socket(folder: Path) -> Path:
    """The proxy's socket file."""
    return folder / "door" / "s"


def _box(setup: BoxSetup, folder: Path, data: Path) -> docker.Box:
    """The container's image, user and folders, each at the same path as outside."""
    program = setup.claude.resolve().parent
    written = (setup.work, folder / "home", folder / "door")
    read = (folder / "python", folder / "harness", folder / "bin", setup.plugin, program, data)
    folders = tuple((path.resolve(), str(path.resolve())) for path in written)
    folders += tuple((path.resolve(), f"{path.resolve()}:ro") for path in read)
    user = f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else ""
    home = str(folder / "home")
    return docker.Box(setup.image, (), folders, str(setup.work), home, user)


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
            raise BoxError("The way to the proxy did not open; can the image run Python?")
        time.sleep(0.2)
