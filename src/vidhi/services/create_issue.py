"""Creates one issue for the team, noting it for a terminal interview."""

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from vidhi.adapters.issue_account import append_to_account
from vidhi.core.issue_account import asked_line, created_line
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


@dataclass(frozen=True)
class NewIssue:
    """What the new issue should hold."""

    title: str
    body: str
    labels: list[str]
    milestone: int | None


def create_issue(github: IssueMaker, account: Path | None, issue: NewIssue) -> int:
    """Ask GitHub for the issue. In a terminal interview, note the request before and the number
    after, so that when GitHub gives none only the request stays noted.
    """
    ask = secrets.token_hex(8)
    if account:
        append_to_account(account, asked_line(ask))
    number = github.create_issue(issue.title, issue.body, issue.labels, issue.milestone)
    if account:
        append_to_account(account, created_line(ask, number))
    return number
