"""Reads and writes GitHub issues for the pipeline and the architecture review."""

from typing import Any, cast

from vidhi.adapters.github_rest import GitHubClient
from vidhi.core.github import Issue
from vidhi.core.secret_scan import mask


class IssueClient(GitHubClient):
    """GitHubClient plus issues: read one, list by label, open one, change one."""

    def issue(self, number: int) -> Issue:
        """One issue with its labels, state, title, body and author."""
        return _issue(self.get(f"/repos/{self.repository}/issues/{number}"))

    def ticket_title(self, number: int) -> str:
        """The title of an issue or PR."""
        return self.issue(number).title

    def labeled_issues(self, label: str, state: str = "open") -> list[Issue]:
        """The issues with this label, newest first, without pull requests."""
        items = self.pages(
            f"/repos/{self.repository}/issues",
            {"state": state, "labels": label, "sort": "created"},
        )
        found = [_issue(item) for item in items if "pull_request" not in item]
        return sorted(found, key=lambda issue: issue.number, reverse=True)

    def create_issue(
        self, title: str, body: str, labels: list[str], milestone: int | None = None
    ) -> int:
        """Open an issue (title and body masked like every post) and return its number."""
        payload: dict[str, Any] = {
            "title": mask(title, known=(self._token,)),
            "body": mask(body, known=(self._token,)),
            "labels": labels,
        }
        if milestone is not None:
            payload["milestone"] = milestone
        data = self._send("POST", f"/repos/{self.repository}/issues", payload)
        return int(data["number"])

    def update_issue(self, number: int, *, body: str | None = None, close: bool = False) -> None:
        """Replace an issue's body and/or close it as not planned (a review that did not finish)."""
        payload: dict[str, Any] = {}
        if body is not None:
            payload["body"] = mask(body, known=(self._token,))
        if close:
            payload.update({"state": "closed", "state_reason": "not_planned"})
        self._send("PATCH", f"/repos/{self.repository}/issues/{number}", payload)

    def edit_issue(
        self, number: int, *, title: str, body: str, milestone: int | None = None
    ) -> None:
        """Replace an issue's title and body (masked like every post), and set its milestone when
        one is given.
        """
        payload: dict[str, Any] = {
            "title": mask(title, known=(self._token,)),
            "body": mask(body, known=(self._token,)),
        }
        if milestone is not None:
            payload["milestone"] = milestone
        self._send("PATCH", f"/repos/{self.repository}/issues/{number}", payload)

    def label_names(self) -> list[str]:
        """The names of the repository's labels."""
        return [str(item["name"]) for item in self.pages(f"/repos/{self.repository}/labels")]

    def open_milestones(self) -> dict[str, int]:
        """The number of each open milestone, by its name."""
        found = self.pages(f"/repos/{self.repository}/milestones", {"state": "open"})
        return {str(item["title"]): int(item["number"]) for item in found}

    def issues_by(self, login: str) -> list[Issue]:
        """The issues this account opened, open and closed, without pull requests."""
        items = self.pages(f"/repos/{self.repository}/issues", {"state": "all", "creator": login})
        return [_issue(item) for item in items if "pull_request" not in item]


def _issue(data: Any) -> Issue:
    """An Issue from GitHub's answer; a deleted author shows as the empty login."""
    item = cast(dict[str, Any], data)
    labels = cast(list[dict[str, Any]], item.get("labels") or [])
    user = cast(dict[str, Any], item.get("user") or {})
    return Issue(
        number=int(item["number"]),
        labels=tuple(str(label["name"]) for label in labels),
        state=str(item.get("state", "open")),
        title=str(item.get("title") or ""),
        body=str(item.get("body") or ""),
        author=str(user.get("login", "")),
        created_at=str(item.get("created_at") or ""),
    )
