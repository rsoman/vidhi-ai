"""The only code that calls docker. Every option is its own list item, never a shell line."""

import os
import subprocess
import time
import uuid
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.processes import TimedOut, run_limited
from vidhi.core.test_runs import DOCKER_FAILED, MEMORY, PROCESSES

# A shell that runs the command and, when the command was killed, waits a second before the
# container ends. Docker often misses that a container ran out of memory if it ends at once.
KEEP_AFTER_KILL = '"$@"; code=$?; [ "$code" -ne 137 ] || sleep 1; exit "$code"'
# How long fetching an image, or asking docker something small, may take.
FETCH_SECONDS = 15 * 60
ASK_SECONDS = 5 * 60
# The exit code of a container that was ended from outside, and how often to ask why.
KILLED = 137
ASK_AGAIN = 10


@dataclass(frozen=True)
class Box:
    """One container to run: its image, the command, and the folders it can see."""

    image: str
    command: tuple[str, ...]
    folders: tuple[tuple[Path | str, str], ...]
    workdir: str
    home: str
    user: str
    network: bool = False
    # Fixed values the project gives its tests, as names and text.
    env: tuple[tuple[str, str], ...] = ()
    # Another container whose network this one joins, to reach the services there.
    shares: str = ""


@dataclass(frozen=True)
class State:
    """How a container that was started to stay running is now."""

    running: bool
    out_of_memory: bool = False


@dataclass(frozen=True)
class Ran:
    """How a container ended."""

    code: int
    out_of_memory: bool = False


def available() -> bool:
    """Whether docker is installed and its service answers."""
    return _succeeds(["docker", "version"], ASK_SECONDS)


def fetch(image: str) -> bool:
    """Whether the image could be downloaded, or is already here."""
    # A name with a digest always means the same image, so one that is here is not asked for again.
    if "@sha256:" in image and _succeeds(["docker", "image", "inspect", image], ASK_SECONDS):
        return True
    return _succeeds(["docker", "pull", "--quiet", image], FETCH_SECONDS)


def has_git(image: str) -> bool:
    """Whether the image holds git, which is needed to prepare the copy of the code."""
    command = ["docker", "run", "--rm", "--network", "none", "--entrypoint", "git"]
    return _succeeds([*command, image, "--version"], ASK_SECONDS)


@contextmanager
def overlay(lower: Path, upper: Path, work: Path) -> Generator[str]:
    """A volume that shows lower, with everything written to it going to upper, so lower never
    changes. Gives the volume's name, or an empty name when it could not be made, and removes the
    volume afterwards."""
    name = f"vidhi-test-{uuid.uuid4().hex}"
    # Without redirect_dir a test could not rename a folder that was installed.
    layers = f"o=lowerdir={lower},upperdir={upper},workdir={work},redirect_dir=on"
    command = ["docker", "volume", "create", "--driver", "local", "--opt", "type=overlay"]
    command += ["--opt", "device=overlay", "--opt", layers, name]
    try:
        # Docker would quietly make an empty volume for a name it does not know.
        yield name if _succeeds(command, ASK_SECONDS) else ""
    finally:
        _succeeds(["docker", "volume", "rm", "--force", name], ASK_SECONDS)


def wipe(folder: Path, image: str) -> None:
    """Empty a folder as the administrator of a container, for what the kernel leaves in the
    layers of a volume, which nobody else may remove."""
    command = ["docker", "run", "--rm", "--network", "none", "--user", "0:0"]
    command += ["--volume", f"{folder}:/leftovers", "--entrypoint", "find", image]
    _succeeds([*command, "/leftovers", "-mindepth", "1", "-delete"], ASK_SECONDS)


def run(box: Box, seconds: int) -> Ran:
    """Run a container to its end and remove it. Raises TimedOut when it takes too long."""
    name = f"vidhi-test-{uuid.uuid4().hex}"
    command = ["docker", "run", "--name", name, *_options(box), box.image]
    command += ["-c", KEEP_AFTER_KILL, "sh", *box.command]
    try:
        try:
            code = run_limited(command, cwd=Path.cwd(), env=dict(os.environ), seconds=seconds)
        except OSError:
            return Ran(DOCKER_FAILED)
        return Ran(code, _ended_for_memory(name, code))
    finally:
        # Removing by force also ends a container that is still running.
        _succeeds(["docker", "rm", "--force", "--volumes", name], ASK_SECONDS)


def keep(box: Box) -> str:
    """Start a container with the box's folders and limits that only waits, to run commands in.
    Gives its name, or an empty name when it could not be started."""
    options = [*_options(box)[:-1], "sleep", "--init"]
    return _detached(options, box.image, ["86400"])


def exec_command(
    name: str,
    workdir: str,
    env: dict[str, str],
    command: list[str],
    *,
    keep_input: bool = False,
) -> list[str]:
    """The command line that runs a command inside a running container with these settings.
    keep_input hands the caller's input on to the command."""
    words = ["docker", "exec", "--workdir", workdir]
    words += ["--interactive"] if keep_input else []
    for key, value in env.items():
        words += ["--env", f"{key}={value}"]
    return [*words, name, *command]


def hold(image: str, user: str) -> str:
    """Start a container that only waits, with no network, for others to join. Gives its name, or
    an empty name when it could not be started."""
    options = ["--network", "none", "--user", user, "--cap-drop", "ALL"]
    options += ["--security-opt", "no-new-privileges", "--entrypoint", "sleep"]
    return _detached(options, image, ["86400"])


def start(holder: str, image: str, env: tuple[tuple[str, str], ...]) -> str:
    """Start a service inside the holder's network, as its image says to, with no folder of this
    machine. Gives its name, or an empty name when it could not be started."""
    options = ["--network", f"container:{holder}", "--pids-limit", str(PROCESSES)]
    options += ["--memory", MEMORY, "--memory-swap", MEMORY]
    for name, value in env:
        options += ["--env", f"{name}={value}"]
    return _detached(options, image, [])


def start_in(name: str, command: list[str]) -> bool:
    """Start a command inside a running container and leave it running."""
    return _succeeds(["docker", "exec", "--detach", name, *command], ASK_SECONDS)


def succeeds_in(name: str, command: tuple[str, ...], seconds: int) -> bool:
    """Whether a command run inside a running container ends well."""
    return _succeeds(["docker", "exec", name, *command], seconds)


def path_in(name: str) -> str:
    """The folders a running container looks in for programs, or "" when it cannot tell."""
    command = ["docker", "exec", name, "sh", "-c", 'printf %s "$PATH"']
    try:
        result = subprocess.run(command, capture_output=True, check=False, timeout=ASK_SECONDS)  # noqa: S603
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.decode(errors="replace") if result.returncode == 0 else ""


def pause(name: str, seconds: int) -> bool:
    """Freeze everything in a running container. True when it is frozen afterwards."""
    return _succeeds(["docker", "pause", name], seconds) or is_paused(name) is True


def unpause(name: str, seconds: int) -> bool:
    """Let a frozen container run on. True when it is running freely afterwards."""
    return _succeeds(["docker", "unpause", name], seconds) or is_paused(name) is False


def is_paused(name: str) -> bool | None:
    """Whether a container is frozen, or None when docker cannot tell."""
    command = ["docker", "inspect", "--format", "{{.State.Paused}}", name]
    try:
        result = subprocess.run(command, capture_output=True, check=False, timeout=ASK_SECONDS)  # noqa: S603
    except (OSError, subprocess.TimeoutExpired):
        return None
    return {b"true": True, b"false": False}.get(result.stdout.strip())


def state(name: str) -> State:
    """Whether a container still runs, and whether it was ended for using too much memory."""
    command = ["docker", "inspect", "--format", "{{.State.Running}} {{.State.OOMKilled}}", name]
    try:
        result = subprocess.run(command, capture_output=True, check=False, timeout=ASK_SECONDS)  # noqa: S603
    except (OSError, subprocess.TimeoutExpired):
        return State(False)
    words = result.stdout.split()
    return State(words[:1] == [b"true"], words[1:2] == [b"true"])


def remove(name: str) -> None:
    """Remove a container, running or not, with the data it stored."""
    _succeeds(["docker", "rm", "--force", "--volumes", name], ASK_SECONDS)


def _detached(options: list[str], image: str, words: list[str]) -> str:
    """Start a container that keeps running and give its name, or an empty name on failure."""
    name = f"vidhi-test-{uuid.uuid4().hex}"
    command = ["docker", "run", "--detach", "--name", name, *options, image, *words]
    started = False
    try:
        started = _succeeds(command, ASK_SECONDS)
    finally:
        # Docker may have made it and then failed, or the harness was asked to end.
        if not started:
            remove(name)
    return name if started else ""


def _options(box: Box) -> Sequence[str]:
    """The docker options of a container: limits, user, folders and network."""
    options = ["--user", box.user, "--pids-limit", str(PROCESSES)]
    options += ["--memory", MEMORY, "--memory-swap", MEMORY]
    options += ["--cap-drop", "ALL", "--security-opt", "no-new-privileges"]
    if box.shares:
        options += ["--network", f"container:{box.shares}"]
    elif not box.network:
        options += ["--network", "none"]
    for folder, inside in box.folders:
        options += ["--volume", f"{folder}:{inside}"]
    for name, value in box.env:
        options += ["--env", f"{name}={value}"]
    options += ["--env", f"HOME={box.home}", "--workdir", box.workdir]
    return [*options, "--entrypoint", "sh"]


def _ended_for_memory(name: str, code: int) -> bool:
    """Whether the container ran out of memory, asking again for one that was killed."""
    if _out_of_memory(name):
        return True
    if code != KILLED:
        return False
    # Docker can note the reason a moment after it has ended the container.
    for _ in range(ASK_AGAIN):
        time.sleep(0.2)
        if _out_of_memory(name):
            return True
    return False


def _out_of_memory(name: str) -> bool:
    """Whether docker ended something in the container for using too much memory."""
    return state(name).out_of_memory


def _succeeds(command: list[str], seconds: int) -> bool:
    """Whether a docker command ran and ended well."""
    try:
        return run_limited(command, cwd=Path.cwd(), env=dict(os.environ), seconds=seconds) == 0
    except (OSError, TimedOut):
        return False
