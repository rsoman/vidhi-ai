"""Release helpers. Stub for the red commit of port 8."""

from pathlib import Path


class ReleaseError(Exception):
    """A release step cannot go ahead."""


def stamped_versions(root: Path) -> list[tuple[str, str]]:
    """Not built yet (red)."""
    raise NotImplementedError


def bump(root: Path, version: str) -> list[str]:
    """Not built yet (red)."""
    raise NotImplementedError


def notes(changelog: str, version: str) -> str:
    """Not built yet (red)."""
    raise NotImplementedError
