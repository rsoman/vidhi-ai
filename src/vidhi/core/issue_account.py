"""The account a terminal interview keeps of the issues it asks GitHub to create: one line of JSON
for each thing that happened, and how to read them back.
"""

import json
from dataclasses import dataclass
from typing import Any, cast

# Names the account file. Only the interview in the terminal sets it.
ACCOUNT_VARIABLE = "VIDHI_ISSUE_ACCOUNT"
# Set in a run that has no account but may open issues only with the harness's command.
BY_COMMAND_VARIABLE = "VIDHI_ISSUES_BY_COMMAND"
UNANSWERED = "a request to create an issue got no clear answer"
UNREADABLE = "the account of what the interview did is missing or cannot be read"


@dataclass(frozen=True)
class IssueAccount:
    """The issues the interview knows it created, and why there may be others it does not know."""

    known: tuple[int, ...] = ()
    unsure: tuple[str, ...] = ()


def open_line() -> str:
    """The first line, written before the interview starts."""
    return _line({"event": "open"})


def asked_line(ask: str) -> str:
    """The line written before GitHub is asked for an issue."""
    return _line({"event": "asked", "ask": ask})


def created_line(ask: str, number: int) -> str:
    """The line written when GitHub gave the new issue its number."""
    return _line({"event": "created", "ask": ask, "number": number})


def read_account(text: str | None) -> IssueAccount:
    """Read the account. text is None when there is no file. Numbers on good lines still count."""
    if text is None:
        return IssueAccount(unsure=(UNREADABLE,))
    lines = text.splitlines()
    events = [_event(line) for line in lines]
    damaged = None in events or events[:1] != [{"event": "open"}]
    asked: set[str] = set()
    answered: set[str] = set()
    known: set[int] = set()
    for event in events:
        match event:
            case {"event": "open"}:
                pass
            case {"event": "asked", "ask": str(ask)}:
                asked.add(ask)
            case {"event": "created", "ask": str(ask), "number": int(number)}:
                damaged = damaged or ask not in asked
                answered.add(ask)
                known.add(number)
            case _:
                damaged = True
    reasons = [(UNANSWERED, bool(asked - answered)), (UNREADABLE, damaged)]
    return IssueAccount(tuple(sorted(known)), tuple(text for text, holds in reasons if holds))


def _line(event: dict[str, object]) -> str:
    """One event as a line of the account."""
    return json.dumps(event) + "\n"


def _event(line: str) -> dict[str, Any] | None:
    """The event on one line, or None when the line cannot be read."""
    try:
        event: object = json.loads(line)
    except ValueError:
        return None
    return cast(dict[str, Any], event) if isinstance(event, dict) else None
