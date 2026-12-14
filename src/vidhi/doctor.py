"""harness-doctor. Stub for the red commit of port 7 row 5."""

from pathlib import Path
from typing import TextIO


def check_project(root: Path, *, generic_dir: Path | None, running_version: str) -> list[str]:
    """Not built yet (red)."""
    raise NotImplementedError


def run_cli(
    root: Path, out: TextIO, err: TextIO, *, generic_dir: Path | None, running_version: str
) -> int:
    """Not built yet (red)."""
    raise NotImplementedError
