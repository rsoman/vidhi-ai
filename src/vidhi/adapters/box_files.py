"""Reads the files the team wrote in the container, which could be anything."""

import os
import stat
from contextlib import suppress
from pathlib import Path

# The largest file of commits read from the container.
BUNDLE_LIMIT = 200 * 1024 * 1024
# The largest file the harness reads back that the team wrote for it.
RETURNED_LIMIT = 2 * 1024 * 1024


def read_bundle(path: Path, *, limit: int = BUNDLE_LIMIT) -> tuple[str, str, bytes]:
    """The branch, commit and commits the container wrote down. Only an ordinary file of a
    sensible size is read; anything else raises ValueError."""
    content = _read_plain(path, limit, "The team's commits")
    first, newline, bundle = content.partition(b"\n")
    words = first.decode("utf-8", errors="replace").split(" ")
    if len(words) != 2 or not newline:
        raise ValueError("The container's commits are not of the expected shape.")
    return words[0], words[1], bundle


def _read_plain(path: Path, limit: int, what: str) -> bytes:
    """A file the team could have made anything of: read only when it is an ordinary file of a
    sensible size, never through a link."""
    # Neither a link is followed nor a pipe waited for.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        with os.fdopen(os.open(path, flags), "rb") as file:
            found = os.fstat(file.fileno())
            if not stat.S_ISREG(found.st_mode) or found.st_size > limit:
                raise ValueError(f"{what} are too large, or not in a file that may be read.")
            return file.read(limit)
    except OSError as error:
        raise ValueError(f"{what} could not be read: {error}") from None


def hand_back(written: Path, wanted: Path) -> None:
    """Copy what the team wrote to where the harness waits for it. Anything but an ordinary file
    of a sensible size is left, as if nothing was written."""
    with suppress(ValueError):
        wanted.write_bytes(_read_plain(written, RETURNED_LIMIT, "The file's contents"))
