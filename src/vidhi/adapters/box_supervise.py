"""Runs one command inside the team's container and ends it when the caller goes away.

Its own text is handed to the container's Python, so it may use only the standard library. The
caller keeps this program's input open. When that input closes, the caller is gone, however it
ended, and everything the command started is ended too.
"""

import ctypes
import os
import select
import signal
import subprocess
import sys
from pathlib import Path

# The system's setting that makes a program the new parent of whatever its children leave behind.
ADOPT_CHILDREN = 36
LOOK_SECONDS = 0.05


def main(line: str, started: str) -> int:
    """Say that the command started, run it and give its exit code."""
    ctypes.CDLL(None).prctl(ADOPT_CHILDREN, 1, 0, 0, 0)
    os.write(2, f"{started}\n".encode())
    child = subprocess.Popen(  # noqa: S603 (the team's own command, inside its container)
        ["bash", "-c", line],  # noqa: S607 (the image's own shell)
        stdin=subprocess.DEVNULL,
    )
    listening = [0]
    while child.poll() is None:
        ready, _, _ = select.select(listening, [], [], LOOK_SECONDS)
        if ready and not os.read(0, 4096):
            end_all()
            listening = []
        reap_adopted(child.pid)
    code = child.wait()
    return 128 - code if code < 0 else code


def reap_adopted(own: int) -> None:
    """Clear away the finished programs that became this one's children, so they do not fill the
    container's limit. The command itself is left for its own wait."""
    for process, state in children_of(os.getpid()):
        if state == "Z" and process != own:
            try:
                os.waitpid(process, os.WNOHANG)
            except ChildProcessError:
                continue


def end_all() -> None:
    """End everything started from here, however it has moved itself, until nothing is left."""
    while found := descendants(os.getpid()):
        for process in found:
            try:
                os.kill(process, signal.SIGKILL)
            except ProcessLookupError:
                continue


def descendants(root: int) -> list[int]:
    """The running processes below this one."""
    found = [process for process, state in children_of(root) if state != "Z"]
    for process in found:
        found += [child for child, state in children_of(process) if state != "Z"]
    return found


def children_of(parent: int) -> list[tuple[int, str]]:
    """The processes whose parent this is, each with its state."""
    found: list[tuple[int, str]] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            # After the name, which may hold anything, come the state and the parent.
            state, above = (entry / "stat").read_text().rsplit(")", 1)[1].split()[:2]
        except OSError:
            continue
        if int(above) == parent:
            found.append((int(entry.name), state))
    return found


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
