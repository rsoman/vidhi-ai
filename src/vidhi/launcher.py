"""The hook launcher (ADR 0001 section 2). Stub for the red commit of port 7 row 3."""

from collections.abc import Callable, Sequence
from pathlib import Path


class LauncherError(Exception):
    """The launcher could not be installed."""


def launcher_path(data_dir: Path, version: str) -> Path:
    """Not built yet (red)."""
    raise NotImplementedError


def ensure_launcher(
    plugin_root: Path,
    data_dir: Path,
    version: str,
    *,
    run: Callable[[Sequence[str]], tuple[int, str]],
    windows: bool,
    wait: float = 300,
) -> Path:
    """Not built yet (red)."""
    raise NotImplementedError
