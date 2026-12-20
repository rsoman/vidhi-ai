"""Stub for the red run."""

from dataclasses import dataclass
from typing import Any

from vidhi.core.outcome import Outcome


@dataclass(frozen=True)
class InteractiveRun:
    """Stub."""

    claude: Any
    interactive: bool = True


def run_interactive_step(*_: Any, **__: Any) -> Outcome:
    """Stub."""
    return Outcome()
