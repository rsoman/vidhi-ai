"""What a step needs to know about the container Claude runs in."""

from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from vidhi.services.team_box import BoxError


class Box(Protocol):
    """The container, as the flows that start Claude see it."""

    refused: tuple[str, ...]

    def check(self, command: list[str], env: dict[str, str]) -> str:
        """Run a command of Claude that does no work, and give what it printed."""
        ...

    def returns(self, file: Path) -> None:
        """Have the next run bring back the file the team writes at this path."""
        ...


def kept(ask: Callable[[], str], failures: list[str]) -> str:
    """What Claude printed. When the container failed, why is added to failures, and what Claude
    had printed by then is still given."""
    try:
        return ask()
    except BoxError as error:
        failures.append(str(error))
        return error.output.stdout if error.output else ""
