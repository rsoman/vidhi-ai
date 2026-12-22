"""Reading and writing issues on GitHub, for the pipeline and the architecture review alike.

A class of its own, so the everyday client stays small and the two callers share one way to read an
issue instead of each keeping its own.
"""

from typing import Any, cast

from vidhi.adapters.github_rest import GitHubClient
from vidhi.core.github import Issue
from vidhi.core.secret_scan import mask


class IssueClient(GitHubClient):
    """GitHubClient plus issues: read one, list by label, open one, change one."""

    def issue(self, number: int) -> Issue:
        """One issue with its labels, state, title, body and author."""
        return _issue(self.get(f"/repos/{self.repository}/issues/{number}"))

    def labeled_issues(self, label: str, state: str = "open") -> list[Issue]:
        """The issues carrying the label, newest first. State is "open", "closed" or "all".

        GitHub lists PRs as issues too; they are left out here so no caller has to.
        """
        items = self.pages(
            f"/repos/{self.repository}/issues",
            {"state": state, "labels": label, "sort": "created"},
        )
        found = [_issue(item) for item in items if "pull_request" not in item]
        return sorted(found, key=lambda issue: issue.number, reverse=True)

    def issues_opened_since(self, since: str) -> list[Issue]:
        """The issues (not PRs) opened at or after since (UTC, such as 2026-12-21T16:00:00Z),
        newest first.

        GitHub's own filter is about the last update, so the opening time is checked here.
        """
        items = self.pages(
            f"/repos/{self.repository}/issues",
            {"state": "all", "since": since, "sort": "created"},
        )
        found = [_issue(item) for item in items if "pull_request" not in item]
        opened = [issue for issue in found if issue.created_at >= since]
        return sorted(opened, key=lambda issue: issue.number, reverse=True)

    def create_issue(self, title: str, body: str, labels: list[str]) -> int:
        """Open an issue (title and body masked like every post) and return its number."""
        data = self._send(
            "POST",
            f"/repos/{self.repository}/issues",
            {
                "title": mask(title, known=(self._token,)),
                "body": mask(body, known=(self._token,)),
                "labels": labels,
            },
        )
        return int(data["number"])

    def update_issue(self, number: int, *, body: str | None = None, close: bool = False) -> None:
        """Replace an issue's body and/or close it as not planned (a review that did not finish)."""
        payload: dict[str, Any] = {}
        if body is not None:
            payload["body"] = mask(body, known=(self._token,))
        if close:
            payload.update({"state": "closed", "state_reason": "not_planned"})
        self._send("PATCH", f"/repos/{self.repository}/issues/{number}", payload)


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
