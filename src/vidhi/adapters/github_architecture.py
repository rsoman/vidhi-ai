"""The GitHub reads and writes the architecture review needs beyond the harness's client: report
issues, merged PRs and the latest release.

A class of its own, so the everyday client stays small.
"""

from typing import Any, cast

from vidhi.adapters.github_rest import GitHubClient
from vidhi.core.constants import ARCHITECTURE_REVIEW_LABEL
from vidhi.core.github import GitHubError, MergedPull, ReportIssue
from vidhi.core.secret_scan import mask


class ArchitectureClient(GitHubClient):
    """GitHubClient plus the report issues, merged PRs and releases the review reads."""

    def create_issue(self, title: str, body: str, labels: list[str]) -> int:
        """Open an issue (body and title masked like every post) and return its number."""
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

    def get_issue(self, number: int) -> ReportIssue:
        """One issue with its body and who opened it."""
        return _report(self.get(f"/repos/{self.repository}/issues/{number}"))

    def report_issues(self) -> list[ReportIssue]:
        """Every issue with the review label, open or closed, newest first. PRs are left out."""
        items = self.pages(
            f"/repos/{self.repository}/issues",
            {"state": "all", "labels": ARCHITECTURE_REVIEW_LABEL, "sort": "created"},
        )
        found = [_report(item) for item in items if "pull_request" not in item]
        return sorted(found, key=lambda issue: issue.number, reverse=True)

    def merged_pulls_since(self, since: str) -> list[MergedPull]:
        """The PRs merged into the default branch after `since` (ISO 8601 UTC; "" means all).

        How: one read for the default branch, then closed PRs, newest update first, page by page. A
        closed PR that was not merged has no merge time and is skipped, and so is one merged into
        another branch. PRs are ordered by when they were last updated, which is never earlier than
        the merge, so reading stops at the first whole page last updated before `since`.
        """
        merged: list[MergedPull] = []
        base = str(self.get(f"/repos/{self.repository}").get("default_branch", ""))
        if not base:
            raise GitHubError("GitHub did not say which branch is the default.")
        page = 1
        while True:
            items = cast(
                list[dict[str, Any]],
                self.get(
                    f"/repos/{self.repository}/pulls",
                    {
                        "state": "closed",
                        "sort": "updated",
                        "direction": "desc",
                        "per_page": "100",
                        "page": str(page),
                    },
                ),
            )
            for item in items:
                at = str(item.get("merged_at") or "")
                into = str(cast(dict[str, Any], item.get("base") or {}).get("ref", ""))
                if at and at > since and into == base:
                    merged.append(MergedPull(int(item["number"]), at))
            stale = bool(items) and all(str(i.get("updated_at") or "") <= since for i in items)
            if len(items) < 100 or (since and stale):
                return merged
            page += 1

    def latest_release_time(self) -> str | None:
        """When the latest published release went out, or None when the repository has none."""
        try:
            data = cast(dict[str, Any], self.get(f"/repos/{self.repository}/releases/latest"))
        except GitHubError as error:
            if error.status == 404:
                return None
            raise
        return str(data.get("published_at") or "") or None


def _report(data: Any) -> ReportIssue:
    """A ReportIssue from GitHub's answer; a deleted author shows as the empty login."""
    item = cast(dict[str, Any], data)
    labels = cast(list[dict[str, Any]], item.get("labels") or [])
    user = cast(dict[str, Any], item.get("user") or {})
    return ReportIssue(
        number=int(item["number"]),
        body=str(item.get("body") or ""),
        author=str(user.get("login", "")),
        created_at=str(item.get("created_at") or ""),
        state=str(item.get("state", "open")),
        labels=tuple(str(label["name"]) for label in labels),
        title=str(item.get("title") or ""),
    )
