"""The GitHub reads the pipeline needs beyond the harness's client, and starting its next run.

A class of its own, so the everyday client stays small.
"""

import re
from typing import Any, cast

from vidhi.adapters.github_issues import IssueClient
from vidhi.core.github import PullRequest

# A line of a PR description that closes an issue. Only a line that starts with the closing word
# counts, so "this does not fix #12" links nothing.
CLOSES = re.compile(
    r"^[ \t]*(?:[-*][ \t]+)?(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?[ \t]+#(\d+)\b",
    re.IGNORECASE | re.MULTILINE,
)


class PipelineClient(IssueClient):
    """IssueClient plus the PRs that close an issue and workflow dispatch."""

    def pulls_closing(self, issue: int) -> list[PullRequest]:
        """Every PR, open or closed, whose description says it closes the issue."""
        items = self.pages(f"/repos/{self.repository}/pulls", {"state": "all"})
        return [
            self.pull_request(int(item["number"]))
            for item in items
            if str(issue) in CLOSES.findall(str(item.get("body") or ""))
        ]

    def issue_closed_by(self, pr: int) -> int | None:
        """The first issue the PR's description says it closes, or None."""
        data = cast(dict[str, Any], self.get(f"/repos/{self.repository}/pulls/{pr}"))
        found = CLOSES.search(str(data.get("body") or ""))
        return int(found.group(1)) if found else None

    def changed_files(self, pr: int) -> list[str]:
        """The paths the PR changes."""
        items = self.pages(f"/repos/{self.repository}/pulls/{pr}/files")
        return [str(item["filename"]) for item in items]

    def dispatch(self, workflow: str, *, ref: str, inputs: dict[str, str]) -> None:
        """Start a workflow file by hand (workflow_dispatch) on ref with these inputs."""
        path = f"/repos/{self.repository}/actions/workflows/{workflow}/dispatches"
        self._send("POST", path, {"ref": ref, "inputs": inputs})
