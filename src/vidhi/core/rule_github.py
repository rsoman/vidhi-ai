"""What adding a rule needs from GitHub."""

from typing import Protocol

from vidhi.core.github import GitHub


class RuleGitHub(GitHub, Protocol):
    """GitHub plus a new branch and a pull request that is ready to merge."""

    def default_branch(self) -> str:
        """The name of the default branch."""
        ...

    def branch_head(self, branch: str) -> str:
        """The newest commit of a branch."""
        ...

    def create_branch(self, branch: str, sha: str) -> None:
        """Start a branch at a commit. A branch left over from before is moved there."""
        ...

    def open_pull_of(self, branch: str) -> int | None:
        """The open pull request of a branch, or None."""
        ...

    def create_pull(
        self, title: str, body: str, head: str, base: str, *, draft: bool = True
    ) -> int:
        """Open a pull request and return its number."""
        ...
