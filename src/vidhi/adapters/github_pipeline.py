"""The extra GitHub calls the pipeline needs, such as starting its next run."""

from typing import Any, cast

from vidhi.adapters.github_issues import IssueClient
from vidhi.adapters.github_rest import raise_for
from vidhi.core.github import Comment, GitHubError, WorkflowRun
from vidhi.core.secret_scan import mask


class PipelineClient(IssueClient):
    """IssueClient plus workflow dispatch and workflow re-runs."""

    def dispatch(self, workflow: str, *, ref: str, inputs: dict[str, str]) -> None:
        """Start a workflow file by hand (workflow_dispatch) on ref with these inputs."""
        path = f"/repos/{self.repository}/actions/workflows/{workflow}/dispatches"
        self._send("POST", path, {"ref": ref, "inputs": inputs})

    def merged_pulls(self, sha: str) -> list[int]:
        """The numbers of the merged PRs that this commit of the default branch came from."""
        found = cast(
            list[dict[str, Any]], self.get(f"/repos/{self.repository}/commits/{sha}/pulls")
        )
        return [int(item["number"]) for item in found if item.get("merged_at")]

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
        """The newest run of a workflow for a commit, or None."""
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

    def diff(self, path: str) -> str:
        """The changes of a pull request or commit as text."""
        response = self._call("GET", path, headers={"Accept": "application/vnd.github.diff"})
        raise_for(response)
        return response.text

    def create_pull(
        self, title: str, body: str, head: str, base: str, *, draft: bool = True
    ) -> int:
        """Open a pull request, a draft unless told (title and body masked like every post)."""
        payload = {
            "title": mask(title, known=(self._token,)),
            "body": mask(body, known=(self._token,)),
            "head": head,
            "base": base,
            "draft": draft,
        }
        return int(self._send("POST", f"/repos/{self.repository}/pulls", payload)["number"])

    def edit_pull(self, number: int, body: str) -> None:
        """Replace a pull request's description, masked too."""
        payload = {"body": mask(body, known=(self._token,))}
        self._send("PATCH", f"/repos/{self.repository}/pulls/{number}", payload)

    def create_review_comment(self, number: int, path: str, line: int, body: str) -> None:
        """Comment on a line of the pull request's latest commit, masked like every post."""
        payload = {
            "body": mask(body, known=(self._token,)),
            "commit_id": self.pull_request(number).head_sha,
            "path": path,
            "line": line,
            "side": "RIGHT",
        }
        self._send("POST", f"/repos/{self.repository}/pulls/{number}/comments", payload)

    def default_branch(self) -> str:
        """The name of the repository's default branch."""
        return str(self.get(f"/repos/{self.repository}").get("default_branch") or "")
