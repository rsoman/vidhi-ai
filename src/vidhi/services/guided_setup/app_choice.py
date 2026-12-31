"""What the agent App step shows and does, and the small helpers that build it."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from vidhi.core.guided_setup import Found, Question, State


@dataclass(frozen=True)
class Choice:
    """What to show, and what a yes to it does."""

    found: Found
    make: Callable[[], str] = lambda: ""


def held(text: str, page: str = "") -> Choice:
    """Only the owner can go on from here."""
    return Choice(Found(State.OWNER, text, page=page))


def ask(text: str, *questions: Question) -> Choice:
    """Ask the owner."""
    return Choice(Found(State.ASK, text, questions))


def full_path(value: str) -> str:
    """A key's path written in full, without quotes. A pasted key is left as it is."""
    value = value.strip()
    if not value or "-----" in value:
        return value
    path = Path(value.strip("\"'"))
    try:
        return str(path.expanduser().resolve())
    except (OSError, RuntimeError):
        return value
