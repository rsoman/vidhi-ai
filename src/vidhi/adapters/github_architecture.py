"""The GitHub reads the architecture review needs beyond issues: merged PRs and the latest release.

A class of its own, so the everyday client stays small.
"""

from typing import Any, cast

from vidhi.adapters.github_issues import IssueClient
from vidhi.core.github import GitHubError, MergedPull


class ArchitectureClient(IssueClient):
    """IssueClient plus the merged PRs and releases the review reads."""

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
