"""The step for the project's repository on GitHub."""

import subprocess
from collections.abc import Mapping

from vidhi.adapters.git import run_git
from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import DONE, Found, State
from vidhi.services.guided_setup.context import NOT_FOUND, Context


class RepositoryStep:
    """A repository on GitHub."""

    id = "repository"
    title = "repository on GitHub"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when the folder's remote is a repository GitHub knows."""
        repository = self.context.repository
        if repository:
            result = self.context.gh.api("GET", f"repos/{repository}")
            if result.ok:
                return DONE
            if result.status != NOT_FOUND:
                return Found(State.OWNER, f"Could not read {repository}: {reason(result)}")
        elif self._git("remote", "get-url", "origin"):
            return Found(State.OWNER, "This folder's remote is not on GitHub. vidhi needs GitHub.")
        return Found(State.OWNER, self._how())

    def apply(self, answers: Mapping[str, str]) -> str:
        """The owner creates the repository."""
        return ""

    def _how(self) -> str:
        """The commands that make the repository and send the code to it."""
        lines = ["This folder needs a repository on GitHub. In your own terminal:", "  git init"]
        if not self._git("rev-parse", "--verify", "HEAD"):
            lines += [
                "  git add -A",
                "  git status    (check that no key or password is listed)",
                '  git commit -m "First commit"',
            ]
        lines.append("  gh repo create <name> --private --source=. --push")
        return "\n".join(lines)

    def _git(self, *args: str) -> str:
        """What git printed, or "" when it could not answer."""
        try:
            return run_git(self.context.root, *args)
        except (OSError, subprocess.CalledProcessError):
            return ""
