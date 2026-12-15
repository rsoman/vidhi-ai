"""Stub for spec 003 (tests first): GitHub settings through gh. Built in the next commit."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

REQUIRED_VARIABLES: dict[str, str] = {}
REQUIRED_SECRETS: dict[str, str] = {}
REQUIRED_CHECKS: tuple[str, ...] = ()


class AppCheckError(Exception):
    """The agent App check could not run."""


@dataclass(frozen=True)
class GhResult:
    """One gh api answer."""

    ok: bool
    status: int | None
    data: Any
    error: str


def github_checks(gh: Any, project: Any, *, app_slug: Callable[[], str]) -> list[Any]:
    """Not built yet."""
    raise NotImplementedError
