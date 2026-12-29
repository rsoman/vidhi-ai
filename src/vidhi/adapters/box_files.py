"""Reads the file of commits the team's container wrote, which could be anything."""

import os
import stat
from pathlib import Path

# The largest file of commits read from the container.
BUNDLE_LIMIT = 200 * 1024 * 1024


def read_bundle(path: Path, *, limit: int = BUNDLE_LIMIT) -> tuple[str, str, bytes]:
    """The branch, commit and commits the container wrote down. Only an ordinary file of a
    sensible size is read; anything else raises ValueError."""
    # Neither a link is followed nor a pipe waited for.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        with os.fdopen(os.open(path, flags), "rb") as file:
            found = os.fstat(file.fileno())
            if not stat.S_ISREG(found.st_mode) or found.st_size > limit:
                raise ValueError(
                    "The team's commits are too large, or not in a file that may be read."
                )
            first, bundle = file.readline(1000), file.read(limit)
    except OSError as error:
        raise ValueError(f"The container's commits could not be read: {error}") from None
    words = first.decode("utf-8", errors="replace").removesuffix("\n").split(" ")
    if len(words) != 2 or not first.endswith(b"\n"):
        raise ValueError("The container's commits are not of the expected shape.")
    return words[0], words[1], bundle
