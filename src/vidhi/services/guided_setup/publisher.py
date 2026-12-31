"""Creates the GitHub repository and pushes the commit that was searched."""

from collections.abc import Mapping
from typing import Any, cast

from vidhi.adapters.git_publish import git, push
from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import StepFailed
from vidhi.services.guided_setup.context import Context


class Publisher:
    """Puts one commit of the folder on GitHub."""

    def __init__(self, context: Context) -> None:
        """Keep what publishing needs."""
        self.context = context

    def first_commit(self, tree: str) -> str:
        """Commit exactly the tree that was searched."""
        root = self.context.root
        commit = git(root, "commit-tree", tree, "-m", "First commit").strip()
        git(root, "update-ref", "HEAD", commit)
        git(root, "read-tree", "HEAD")
        return commit

    def publish(self, commit: str, answers: Mapping[str, str]) -> str:
        """Create the repository if it is not there, point origin at it and push the commit."""
        root = self.context.root
        repository = self._create(answers)
        verb = "set-url" if "origin" in git(root, "remote").split() else "add"
        git(root, "remote", verb, "origin", f"https://github.com/{repository}.git")
        branch = git(root, "branch", "--show-current").strip() or "main"
        push(root, self.context.remote_url(repository), commit, branch)
        return f"Pushed to https://github.com/{repository}."

    def full_name(self, name: str) -> str:
        """owner/name, with the signed-in person as owner when none is given."""
        return name if "/" in name else f"{self._login()}/{name}"

    def _login(self) -> str:
        """The signed-in person, or "" when GitHub does not say."""
        user = self.context.gh.api("GET", "user")
        return str(cast(dict[str, Any], user.data).get("login", "")) if user.ok else ""

    def _create(self, answers: Mapping[str, str]) -> str:
        """Create the repository, or take the one already named by the remote or an empty one."""
        gh = self.context.gh
        repository = self.context.repository or self.full_name(answers.get("name", "").strip())
        if gh.api("GET", f"repos/{repository}").ok:
            return repository
        owner, name = repository.split("/", 1)
        path = "user/repos" if owner.lower() == self._login().lower() else f"orgs/{owner}/repos"
        public = answers.get("visibility") == "public" and answers.get("public_yes") == "yes"
        made = gh.api("POST", path, {"name": name, "private": not public})
        if not made.ok:
            raise StepFailed(f"GitHub refused the name `{name}`: {reason(made)}. Choose another.")
        return repository
