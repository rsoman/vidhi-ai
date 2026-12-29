"""Starts the container a team step's commands run in, and its way out."""

import os
import shutil
import tempfile
import time
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import IO

from vidhi.adapters import docker
from vidhi.adapters.box_install import copy_plugin, install_harness
from vidhi.adapters.claude_cli import ClaudeOutput
from vidhi.adapters.door import Allowed, Reach, open_door
from vidhi.adapters.processes import TimedOut, endings_raise, run_limited
from vidhi.core.box_commands import BoxAnswer, BoxCall
from vidhi.core.box_env import PROXY_NAMES, box_env
from vidhi.core.constants import SETTINGS_VARIABLE
from vidhi.services.box_guard import BoxSettings, save_box
from vidhi.services.box_shell import WRAPPER, wrapper_script

PORT = 8765
# Asks the proxy, through the way inside, whether it still answers.
ALIVE = (
    "import urllib.request as u; o = u.build_opener(u.ProxyHandler({{}})); "
    "o.open('http://127.0.0.1:{port}/alive', timeout=10).read()"
)
# How long the way to the proxy may take to open inside the container.
READY_SECONDS = 30


class BoxError(ValueError):
    """The step could not run in the container, or its work could not be taken back."""

    def __init__(self, message: str, output: ClaudeOutput | None = None) -> None:
        """Keep what Claude said, when it did run."""
        super().__init__(message)
        self.output = output


@dataclass(frozen=True)
class BoxSetup:
    """What one step's container is made from and may reach."""

    image: str
    # The team's own clone, and the temporary folder that Claude's file tools share.
    work: Path
    temp: Path
    # Claude Code's own temporary folder, which the container does not see.
    claude_temp: Path
    # The harness's plugin folder, only read inside.
    plugin: Path
    sites: tuple[str, ...]
    # The run's settings, of which only a few go inside.
    env: Mapping[str, str] = field(default_factory=dict[str, str], repr=False)
    commands: Callable[[BoxCall], BoxAnswer] | None = None
    # A folder with the default branch's harness settings, read instead of the team's clone's.
    settings: Path | None = None
    # A container whose network this one joins, to reach the services there.
    network: str = ""
    # Fixed values the project gives its tests, as names and text.
    values: tuple[tuple[str, str], ...] = ()
    # Files outside the step's folders that the harness waits for.
    returned: tuple[Path, ...] = ()


@dataclass(frozen=True)
class TeamBox:
    """A running container for the team's commands."""

    name: str
    folder: Path
    setup: BoxSetup
    # The settings every command inside has.
    env: dict[str, str]
    refusals: list[str] = field(default_factory=list[str])
    # Whether the proxy has every place taken, so that it cannot answer anyone new.
    busy: Callable[[], bool] = lambda: False

    @property
    def box(self) -> Path:
        """The folder that describes the container, which the container cannot see."""
        return self.folder / "box"

    @property
    def wrapper(self) -> Path:
        """The program that runs a command of Claude Code in the container."""
        return self.box / WRAPPER

    def refused(self) -> tuple[str, ...]:
        """What the proxy has refused so far."""
        return tuple(self.refusals)

    def answers(self) -> bool:
        """Whether the proxy still answers from inside the container."""
        python = str(self.folder / "harness" / "bin" / "python")
        command = (python, "-I", "-c", ALIVE.format(port=PORT))
        return docker.succeeds_in(self.name, command, READY_SECONDS)

    def run(
        self,
        words: list[str],
        *,
        folder: str = ".",
        seconds: int,
        log: IO[bytes] | None = None,
    ) -> bool:
        """Run a command in the container, from a folder of the clone, and say whether it ended
        well. What it prints goes to the log."""
        where = str(self.setup.work / folder)
        full = docker.exec_command(self.name, where, self.env, words)
        try:
            here = Path.cwd()
            code = run_limited(full, cwd=here, env=dict(os.environ), seconds=seconds, log=log)
        except (OSError, TimedOut):
            return False
        return code == 0


@contextmanager
def open_box(setup: BoxSetup, reach: Reach | None = None) -> Generator[TeamBox]:
    """Start the proxy and the container for one step, and remove both afterwards, also when the
    harness is asked to end."""
    # A short folder, because a socket's path may not be long.
    folder = Path(tempfile.mkdtemp(prefix="vidhi")).resolve()
    try:
        with endings_raise():
            _prepare(setup, folder)
            allowed = Allowed(setup.sites, setup.commands)
            with open_door(_socket(folder), allowed, reach) as door:
                name = docker.keep(_box(setup, folder))
                if not name:
                    raise BoxError(f"The team's container could not be started: {setup.image}")
                try:
                    _open_way(name, folder)
                    env = _inside(setup, folder, name)
                    team = TeamBox(name, folder, setup, env, door.refusals, door.busy)
                    _describe(team)
                    yield team
                finally:
                    docker.remove(name)
    finally:
        _clear(folder)


def _socket(folder: Path) -> Path:
    """The proxy's socket file."""
    return folder / "door" / "s"


def _prepare(setup: BoxSetup, folder: Path) -> None:
    """Put everything the container reads into the step's folder."""
    for name in ("home", "door", "out", "box"):
        (folder / name).mkdir()
    copy_plugin(setup.plugin, folder / "plugin")
    if setup.settings:
        shutil.copytree(setup.settings, folder / "default")
    install_harness(folder / "plugin", folder)


def _box(setup: BoxSetup, folder: Path) -> docker.Box:
    """The container's image, user and folders, each at the same path as outside."""
    home = folder / "home"
    written = [setup.work, setup.temp, home, folder / "door", folder / "out"]
    read = [folder / name for name in ("python", "harness", "bin", "plugin")]
    read += [folder / "default"] if setup.settings else []
    folders = tuple((path, str(path)) for path in written)
    folders += tuple((path, f"{path}:ro") for path in read)
    user = f"{os.getuid()}:{os.getgid()}" if hasattr(os, "getuid") else ""
    empty = tuple((name, "") for name in PROXY_NAMES)
    box = docker.Box(setup.image, (), folders, str(setup.work), str(home), user, env=empty)
    return replace(box, shares=setup.network)


def _inside(setup: BoxSetup, folder: Path, name: str) -> dict[str, str]:
    """The settings in the container: the project's fixed values, then the harness's own,
    which the project cannot replace."""
    inside = box_env(setup.env, port=PORT, socket=str(_socket(folder)))
    inside["CLAUDE_PLUGIN_ROOT"] = str(folder / "plugin")
    if setup.settings:
        inside[SETTINGS_VARIABLE] = str(folder / "default")
    inside["TMPDIR"] = str(setup.temp)
    path = docker.path_in(name)
    if not path:
        raise BoxError("The container could not be asked where its programs are.")
    # The stand-in commands come first.
    inside["PATH"] = f"{folder / 'bin'}:{path}"
    return {**dict(setup.values), **inside}


def _describe(team: TeamBox) -> None:
    """Write what the guard and the wrapper need to know, and write the wrapper."""
    read_only = [team.folder / "plugin"]
    read_only += [team.folder / "default"] if team.setup.settings else []
    described = BoxSettings(
        name=team.name,
        clone=team.setup.work,
        temp=team.setup.temp,
        claude_temp=team.setup.claude_temp,
        read_only=tuple(read_only),
        returned=team.setup.returned,
        env=tuple(team.env.items()),
        python=str(team.folder / "harness" / "bin" / "python"),
    )
    save_box(team.box, described)
    wrapper_script(team.box)


def _clear(folder: Path) -> None:
    """Remove the step's folder, also what the team made unreadable. Never raises: a leftover
    must not cost the step its work."""
    for root, folders, _ in os.walk(folder):
        for name in folders:
            path = Path(root) / name
            # A folder tree the team made too deep cannot be named in one path.
            with suppress(OSError):
                if not path.is_symlink():
                    path.chmod(0o700)
    with suppress(OSError, RecursionError):
        shutil.rmtree(folder, ignore_errors=True)


def _open_way(name: str, folder: Path) -> None:
    """Start the local address for the proxy inside the container and wait until it answers."""
    python = str(folder / "harness" / "bin" / "python")
    forward = [python, "-I", "-m", "vidhi.adapters.box_forward", str(PORT), str(_socket(folder))]
    look = f"import socket; socket.create_connection(('127.0.0.1', {PORT}), 1).close()"
    if not docker.start_in(name, forward):
        raise BoxError("The way to the proxy could not be started in the container.")
    deadline = time.monotonic() + READY_SECONDS
    while not docker.succeeds_in(name, (python, "-I", "-c", look), READY_SECONDS):
        if time.monotonic() >= deadline:
            raise BoxError("The way to the proxy did not open: the image must use glibc, not musl.")
        time.sleep(0.2)
