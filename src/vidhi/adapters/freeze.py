"""Keeps a team's container frozen while any file tool is running.

Each hook runs as its own process, so the calls that hold the freeze are listed in a file, and a
lock on a second file lets one process change the list at a time.
"""

import json
import sys
import time
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from pathlib import Path
from typing import TypedDict

from vidhi.adapters import docker

if sys.platform != "win32":
    import fcntl

# Well under the time Claude Code gives a hook, so a slow one is refused and not cut off.
DOCKER_SECONDS = 30
LOCK_SECONDS = 60
STATE_FILE = "freeze.json"
LOCK_FILE = "freeze.lock"


class State(TypedDict):
    """Whether the container was frozen, and since when each call has held it."""

    frozen: bool
    calls: dict[str, float]


class Freeze:
    """The freeze of one step's container, kept in a folder the container cannot see."""

    def __init__(self, folder: Path, name: str) -> None:
        """Note the folder for the list and the name of the container."""
        self.folder = folder
        self.name = name

    def hold(self, call: str) -> bool:
        """Freeze the container for a call. False when it could not be frozen."""
        with self._locked() as state:
            # Listed first: if this is cut off, the harness still sees a call to clean up after.
            state["calls"][call] = time.time()
            if not state["frozen"]:
                self._save(state)
                if not docker.pause(self.name, DOCKER_SECONDS):
                    del state["calls"][call]
                    return False
                state["frozen"] = True
        return True

    def release(self, calls: Iterable[str]) -> bool:
        """Let go for these calls, and release the container after the last one. False when it
        could not be released."""
        with self._locked() as state:
            held = [call for call in calls if call in state["calls"]]
            if not held:
                return True
            if len(held) < len(state["calls"]):
                for call in held:
                    del state["calls"][call]
                return True
            return self._unfreeze(state)

    def release_all(self) -> bool:
        """Release the container whatever the list says, before the harness itself needs it."""
        with self._locked() as state:
            return self._unfreeze(state)

    def _unfreeze(self, state: State) -> bool:
        """Release the container, and forget the calls only once it runs."""
        # Noted first: if this is cut off, the next call freezes again.
        state["frozen"] = False
        self._save(state)
        if not docker.unpause(self.name, DOCKER_SECONDS):
            return False
        state["calls"].clear()
        return True

    def held(self) -> bool:
        """Whether any call holds the freeze."""
        return bool(self._read()["calls"])

    def age(self) -> float:
        """For how many seconds the oldest call has held the freeze, or 0."""
        since = self._read()["calls"].values()
        return time.time() - min(since) if since else 0

    def _read(self) -> State:
        """The list as it is on disk."""
        try:
            return json.loads((self.folder / STATE_FILE).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return State(frozen=False, calls={})

    def _save(self, state: State) -> None:
        """Write the list in one move, so a reader never sees half of it."""
        new = self.folder / f"{STATE_FILE}.new"
        new.write_text(json.dumps(state), encoding="utf-8")
        new.replace(self.folder / STATE_FILE)

    @contextmanager
    def _locked(self) -> Generator[State]:
        """Hold the lock, hand out the list and save it afterwards."""
        with (self.folder / LOCK_FILE).open("a") as file:
            deadline = time.monotonic() + LOCK_SECONDS
            while sys.platform != "win32":
                try:
                    fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() > deadline:
                        raise TimeoutError("the freeze is locked by another call") from None
                    time.sleep(0.01)
            state = self._read()
            yield state
            self._save(state)
