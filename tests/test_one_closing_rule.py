"""Smaller checks of the one rule for which issue a PR belongs to. No network."""

import re
from pathlib import Path

import httpx
import pytest

from vidhi.adapters.github_rest import GitHubClient
from vidhi.core.github import GitHubError

SOURCE = Path(__file__).parents[1] / "src" / "vidhi"
# A closing word as it would be written inside a pattern.
CLOSING_PATTERN = re.compile(r"close\[sd\]\?")


def _client(body: str, *, status: int = 200) -> GitHubClient:
    """A client whose PR 12 has this description; 7 and 9 are issues and 5 is a PR."""

    def handler(request: httpx.Request) -> httpx.Response:
        number = int(request.url.path.rsplit("/", 1)[1])
        if number == 12:
            return httpx.Response(200, json={"pull_request": {}, "body": body})
        if number == 5:
            return httpx.Response(200, json={"pull_request": {}, "body": ""})
        if number in (7, 9):
            return httpx.Response(200, json={})
        return httpx.Response(status if status != 200 else 404, json={"message": "no"})

    return GitHubClient(
        token="t", repository="acme/example", transport=httpx.MockTransport(handler)
    )


def test_the_issues_a_pr_closes_come_lowest_first() -> None:
    """Order does not follow the description."""
    github = _client("Closes #9\nCloses #7")
    assert github.issues_closed(12) == (7, 9)
    assert github.issue_closed_by(12) == 7


@pytest.mark.parametrize("status", [404, 410])
def test_a_pr_and_a_number_github_does_not_have_are_skipped(status: int) -> None:
    """Only real issues count."""
    assert _client("Closes #5\nCloses #6\nCloses #9", status=status).issues_closed(12) == (9,)


def test_any_other_failed_read_is_an_error() -> None:
    """A failure of GitHub is raised."""
    with pytest.raises(GitHubError):
        _client("Closes #6", status=500).issues_closed(12)


def test_an_issue_closes_nothing() -> None:
    """Only a PR closes issues."""
    assert _client("Closes #9").issues_closed(7) == ()


def test_a_description_already_read_is_not_read_again() -> None:
    """A description in hand is used as it is."""
    assert _client("").issues_in("Closes #9\nCloses #7") == (7, 9)


def test_there_is_one_reader_of_closing_lines() -> None:
    """No other module reads closing words."""
    found = [
        path.relative_to(SOURCE).as_posix()
        for path in SOURCE.rglob("*.py")
        if CLOSING_PATTERN.search(path.read_text(encoding="utf-8"))
    ]
    assert found == ["adapters/github_files.py"]
