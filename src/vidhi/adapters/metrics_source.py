"""Reads what harness-metrics needs from GitHub.

Per PR: the PR itself (for additions and deletions), its comments, its commits, the check runs on
the first commit CI ran on, its spec and the comments of the issue it closes. About six requests
per PR, all reads.
"""

import re
from datetime import date
from typing import Any, cast

from vidhi.adapters.github_rest import GitHubClient
from vidhi.core.pr_record import PrRecord
from vidhi.core.question_counts import issue_named

SPEC_PATH = re.compile(r"specs/\d{3}-[\w-]+\.md")


class GitHubMetricsSource:
    """The metrics' MetricsSource on the real GitHub: reads only, through one GitHubClient."""

    def __init__(self, client: GitHubClient, *, since: date | None = None) -> None:
        """Read through client, for the repository the client was made for. With since, only PRs
        opened on or after that day (UTC) are read."""
        self._client = client
        self._since = since
        self._base = f"/repos/{client.repository}"

    def metric_prs(self) -> list[PrRecord]:
        """Every PR (state=all) as a PrRecord, about five reads per PR.

        Older PRs are dropped from the list before their reads, which saves the hourly quota. The
        first ten characters of GitHub's time are the date, so they compare as text.
        """
        listed = self._client.pages(f"{self._base}/pulls", {"state": "all"})
        first = self._since.isoformat() if self._since else ""
        return [self._record(item) for item in listed if str(item["created_at"])[:10] >= first]

    def escaped_defect_bodies(self) -> list[str]:
        """The bodies of issues labelled escaped-defect, leaving out PRs."""
        issues = self._client.pages(
            f"{self._base}/issues", {"state": "all", "labels": "escaped-defect"}
        )
        # The issues endpoint also lists pull requests; they carry a pull_request key.
        return [str(item.get("body") or "") for item in issues if "pull_request" not in item]

    def _record(self, item: dict[str, Any]) -> PrRecord:
        """One PrRecord from a listed PR: its size, comments, commits, first checks and spec."""
        number = int(item["number"])
        detail = cast(dict[str, Any], self._client.get(f"{self._base}/pulls/{number}"))
        commits = self._client.pages(f"{self._base}/pulls/{number}/commits")
        merged_at = item.get("merged_at")
        issue = issue_named(str(item.get("body") or ""))
        labels = cast(list[dict[str, Any]], item.get("labels") or [])
        return PrRecord(
            number=number,
            title=str(item.get("title") or ""),
            state="merged" if merged_at else str(item.get("state") or "open"),
            labels=tuple(str(label["name"]) for label in labels),
            created_at=str(item.get("created_at") or ""),
            merged_at=str(merged_at) if merged_at else None,
            additions=int(detail.get("additions") or 0),
            deletions=int(detail.get("deletions") or 0),
            comments=tuple(self._client.comments(number)),
            commit_dates=tuple(_commit_date(commit) for commit in commits),
            first_commit_checks=self._first_checks(commits),
            spec_text=self._spec(number, item),
            issue_number=issue,
            issue_comments=tuple(self._client.comments(issue)) if issue else (),
        )

    def _first_checks(self, commits: list[dict[str, Any]]) -> tuple[str | None, ...]:
        """Checks of the first commit CI ran on. Commits pushed before the PR opened have none."""
        for commit in commits:
            checks = self._checks(str(commit["sha"]))
            if checks:
                return checks
        return ()

    def _checks(self, sha: str) -> tuple[str | None, ...]:
        """The conclusions of every check run on a commit, page by page (None while running)."""
        conclusions: list[str | None] = []
        page = 1
        while True:
            data = cast(
                dict[str, Any],
                self._client.get(
                    f"{self._base}/commits/{sha}/check-runs",
                    {"per_page": "100", "page": str(page)},
                ),
            )
            runs = cast(list[dict[str, Any]], data.get("check_runs") or [])
            conclusions.extend(
                str(run["conclusion"]) if run.get("conclusion") else None for run in runs
            )
            if len(runs) < 100:
                return tuple(conclusions)
            page += 1

    def _spec(self, number: int, item: dict[str, Any]) -> str | None:
        """The spec the PR changes, else the first spec its description names, at the PR head."""
        files = self._client.pages(f"{self._base}/pulls/{number}/files")
        paths = [str(f["filename"]) for f in files if SPEC_PATH.fullmatch(str(f["filename"]))]
        if not paths:
            paths = SPEC_PATH.findall(str(item.get("body") or ""))
        if not paths:
            return None
        head = cast(dict[str, Any], item.get("head") or {})
        return self._client.get_text(
            f"{self._base}/contents/{paths[0]}", {"ref": str(head.get("sha", ""))}
        )


def _commit_date(commit: dict[str, Any]) -> str:
    """The committer date of one commit from the PR commits list, or empty."""
    details = cast(dict[str, Any], commit.get("commit") or {})
    committer = cast(dict[str, Any], details.get("committer") or {})
    return str(committer.get("date") or "")
