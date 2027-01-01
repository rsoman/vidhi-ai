"""The GitHub calls that adding a rule needs."""

from typing import Any, cast

from vidhi.adapters.github_pipeline import PipelineClient
from vidhi.core.github import GitHubError
from vidhi.core.rule_request import BRANCH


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

    def open_rule_pulls(self) -> list[tuple[int, str]]:
        """The number and branch of each open rule pull request."""
        found = self.pages(f"/repos/{self.repository}/pulls", {"state": "open"})
        # A pull request from a copy of the repository is not one of ours, whatever its name.
        ours = [item for item in found if self._is_here(item["head"])]
        pulls = [(int(item["number"]), str(item["head"]["ref"])) for item in ours]
        return [(number, branch) for number, branch in pulls if branch.startswith(BRANCH)]

    def _is_here(self, head: dict[str, Any]) -> bool:
        """Whether a pull request's branch lives in this repository."""
        repo = cast(dict[str, Any], head.get("repo") or {})
        return repo.get("full_name") == self.repository
