"""Creates one issue for the interview in the terminal and notes what was asked and answered."""

from collections.abc import Callable
from typing import Protocol

from vidhi.core.project import Project


class IssueMaker(Protocol):
    """What creating an issue needs from GitHub."""

    def create_issue(
        self, title: str, body: str, labels: list[str], milestone: int | None = None
    ) -> int:
        """Open an issue and return its number."""
        ...


# Makes a GitHub client for the project from a token.
ClientFor = Callable[[Project, str], IssueMaker]
