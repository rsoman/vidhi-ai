"""The GitHub calls that adding a rule needs."""

from typing import Any, cast

from vidhi.adapters.github_pipeline import PipelineClient
from vidhi.core.github import GitHubError


class RuleClient(PipelineClient):
    """PipelineClient plus new branches."""

    def branch_head(self, branch: str) -> str:
        """The newest commit of a branch."""
        data = cast(dict[str, Any], self.get(f"/repos/{self.repository}/git/ref/heads/{branch}"))
        return str(data["object"]["sha"])

    def create_branch(self, branch: str, sha: str) -> None:
        """Start a branch at a commit. A branch of ours left over from before is moved there."""
        refs = f"/repos/{self.repository}/git/refs"
        try:
            self._send("POST", refs, {"ref": f"refs/heads/{branch}", "sha": sha})
        except GitHubError as error:
            # GitHub answers 422 when the branch is there already.
            if error.status != 422:
                raise
            self._send("PATCH", f"{refs}/heads/{branch}", {"sha": sha, "force": True})

    def open_pull_of(self, branch: str) -> int | None:
        """The open pull request of a branch, or None."""
        owner = self.repository.split("/")[0]
        found = self.pages(
            f"/repos/{self.repository}/pulls", {"state": "open", "head": f"{owner}:{branch}"}
        )
        return int(found[0]["number"]) if found else None
