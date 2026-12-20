"""Stub for the red run."""

from dataclasses import dataclass
from enum import Enum
from typing import Any

from vidhi.core.commands import OwnerCommand
from vidhi.core.github import Comment

INTERVIEW = "interview"
SHORT_MARKER = "--short"
DRAFT_KIND = "interview-draft"
CREATE = OwnerCommand("/create", False, "stub")


class Move(Enum):
    """Stub."""

    NOTHING = "nothing"
    ASK = "ask"
    CREATE = "create"
    TOO_EARLY = "too-early"


@dataclass(frozen=True)
class InterviewEvent:
    """Stub."""

    comment: Comment | None = None


def draft_marker(project: str) -> str:
    """Stub."""
    return ""


def is_short(issue: Any) -> bool:
    """Stub."""
    return False


def next_interview_move(*_: Any, **__: Any) -> Move:
    """Stub."""
    return Move.NOTHING
