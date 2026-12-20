"""The GitHub reads the pipeline needs beyond the harness's client, starting its next run, and
running the test guard again after an approver's allow comment.

A class of its own, so the everyday client stays small.
"""

import re
from typing import Any, cast

from vidhi.adapters.github_issues import IssueClient
from vidhi.core.github import Comment, GitHubError, PullRequest, WorkflowRun

# A line of a PR description that closes an issue. Only a line that starts with the closing word
# counts, so "this does not fix #12" links nothing.
CLOSES = re.compile(
    r"^[ \t]*(?:[-*][ \t]+)?(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?[ \t]+#(\d+)\b",
    re.IGNORECASE | re.MULTILINE,
)


class PipelineClient(IssueClient):
    """IssueClient plus the PRs that close an issue, workflow dispatch and workflow re-runs."""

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

    def comment(self, comment_id: int) -> Comment:
        """One comment by its id, with its author's login ("" for a deleted account)."""
        item = cast(
            dict[str, Any], self.get(f"/repos/{self.repository}/issues/comments/{comment_id}")
        )
        user = cast(dict[str, Any], item.get("user") or {})
        return Comment(
            id=int(item["id"]), body=str(item.get("body") or ""), author=str(user.get("login", ""))
        )

    def latest_run(self, workflow: str, head_sha: str) -> WorkflowRun | None:
        """The newest run of the workflow file for this commit, or None.

        How: GitHub lists a workflow's runs newest first, filtered by head commit, so the first
        one is the latest. A 404 means the project has no such workflow file, which leaves
        nothing to re-run either, so it is None too.
        """
        path = f"/repos/{self.repository}/actions/workflows/{workflow}/runs"
        try:
            data = cast(dict[str, Any], self.get(path, {"head_sha": head_sha, "per_page": "1"}))
        except GitHubError as error:
            if error.status == 404:
                return None
            raise
        runs = cast(list[dict[str, Any]], data.get("workflow_runs") or [])
        if not runs:
            return None
        return WorkflowRun(id=int(runs[0]["id"]), status=str(runs[0].get("status", "")))

    def rerun(self, run_id: int) -> None:
        """Ask GitHub to run every job of this workflow run again, as a new attempt of the same
        run: it keeps its event and commit, so its check lands on the same PR commit."""
        self._send("POST", f"/repos/{self.repository}/actions/runs/{run_id}/rerun", None)
