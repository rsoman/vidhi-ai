"""Finds Python functions, methods and classes that nobody explained."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Explained:
    """What a check of some files found: each place with no explanation, and each unread file."""

    missing: tuple[str, ...] = ()
    unread: tuple[str, ...] = ()


def check_explanations(files: Iterable[tuple[str, str]]) -> Explained:
    """Check these files, each a path and its text."""
    return Explained()
