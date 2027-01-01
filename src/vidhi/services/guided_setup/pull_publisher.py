"""Pushes the setup changes to a new branch and opens the pull request."""

import tempfile
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.git_publish import GitFailed, git, push
from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import StepFailed
from vidhi.services.guided_setup.context import Context
from vidhi.services.guided_setup.setup_changes import Built, copy_default_branch

BRANCH = "vidhi-setup"


class PullPublisher:
    """Turns built changes into a pull request."""

    def __init__(self, context: Context) -> None:
        """Keep what publishing needs."""
        self.context = context

    def publish(self, built: Built) -> str:
        """Write exactly the built bytes on the same commit, push them and open the pull
        request."""
        repository = self.context.repository
        try:
            with tempfile.TemporaryDirectory(prefix="vidhi-setup-") as folder:
                root = Path(folder)
                if copy_default_branch(self.context, root) != built.base:
                    raise StepFailed("The default branch has moved. Nothing was pushed.")
                for name, content in built.files.items():
                    (root / name).parent.mkdir(parents=True, exist_ok=True)
                    (root / name).write_bytes(content)
                git(root, "add", "-A", "-f", "--", *built.files)
                git(root, "commit", "-q", "-m", "Set up vidhi")
                branch = self._free_branch(root)
                push(root, self.context.remote_url(repository), "HEAD", branch)
        except (GitFailed, OSError) as error:
            raise StepFailed(f"Git could not push the setup branch: {error}") from error
        return self._open(branch)

    def _open(self, branch: str) -> str:
        """Open the pull request."""
        repository = self.context.repository
        repo = self.context.gh.api("GET", f"repos/{repository}")
        default = str(cast(dict[str, Any], repo.data).get("default_branch", "main"))
        made = self.context.gh.api(
            "POST",
            f"repos/{repository}/pulls",
            {
                "title": "Set up vidhi",
                "head": branch,
                "base": default,
                "body": "Adds the harness's files. Review and merge.",
            },
        )
        if not made.ok:
            raise StepFailed(f"GitHub refused the pull request: {reason(made)}")
        return f"Opened {cast(dict[str, Any], made.data).get('html_url', '')}"

    def _free_branch(self, root: Path) -> str:
        """A branch name GitHub does not have yet, so no branch is written over."""
        url = self.context.remote_url(self.context.repository)
        listed = git(root, "ls-remote", "--heads", url)
        taken = {line.split("refs/heads/")[-1] for line in listed.splitlines()}
        number, name = 1, BRANCH
        while name in taken:
            number += 1
            name = f"{BRANCH}-{number}"
        return name
