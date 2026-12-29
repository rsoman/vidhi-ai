"""Watches a step's container while Claude Code works, and ends Claude when it cannot be used."""

import threading
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field

from vidhi.adapters import docker
from vidhi.adapters.freeze import Freeze
from vidhi.services.box_guard import BROKEN_FILE, GONE
from vidhi.services.team_box import TeamBox


@dataclass(frozen=True)
class Limits:
    """How often to look, how many tries of the way out in a row may fail, and how long any file
    tool may hold the container frozen."""

    every: float
    tries: int
    freeze: float


@dataclass
class Watch:
    """What the watcher found, and the sign for Claude to be ended."""

    stop: threading.Event = field(default_factory=threading.Event)
    reason: str = ""


def trouble(team: TeamBox, limits: Limits) -> str:
    """Why the step's container can no longer be used, or ""."""
    try:
        if not docker.state(team.name).running or not team.wrapper.is_file():
            return GONE
        mark = team.box / BROKEN_FILE
        if mark.exists():
            return mark.read_text(encoding="utf-8") or GONE
        return GONE if Freeze(team.box, team.name).age() > limits.freeze else ""
    except Exception:  # what cannot be checked is not trusted
        return GONE


@contextmanager
def watched(team: TeamBox, limits: Limits) -> Generator[Watch]:
    """Watch the container during the block. On trouble the guard is told to refuse, the
    container is removed and Claude is to be ended."""
    watch = Watch()
    over = threading.Event()

    def look() -> None:
        """Look now and then until the block is over or something is wrong."""
        failed = 0
        while not over.wait(limits.every):
            reason = trouble(team, limits)
            if not reason:
                failed = _failed_tries(team, failed)
                reason = GONE if failed >= limits.tries else ""
            if reason and not over.is_set():
                _give_up(team, watch, reason)
                return

    watcher = threading.Thread(target=look)
    watcher.start()
    try:
        yield watch
    finally:
        over.set()
        watcher.join()


def _failed_tries(team: TeamBox, failed: int) -> int:
    """How many tries of the way out have now failed in a row."""
    try:
        if team.busy() or team.answers():
            return 0
        # Nothing can be tried inside a frozen container.
        return failed if Freeze(team.box, team.name).held() else failed + 1
    except Exception:  # a try that cannot be made has failed
        return failed + 1


def _give_up(team: TeamBox, watch: Watch, reason: str) -> None:
    """Leave the mark first, so that no tool passes, then end the container and Claude."""
    mark = team.box / BROKEN_FILE
    if not mark.exists():
        mark.touch()
    watch.reason = reason
    watch.stop.set()
    docker.remove(team.name)
