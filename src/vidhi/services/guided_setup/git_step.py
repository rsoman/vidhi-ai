"""The step that gives a folder of code a Git repository."""

from collections.abc import Mapping

from vidhi.adapters.git_publish import GitFailed, git
from vidhi.core.guided_setup import DONE, Found, State, StepFailed
from vidhi.services.guided_setup.context import Context


class GitStep:
    """A Git repository in the folder."""

    id = "git"
    title = "Git repository"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when the folder has one."""
        if (self.context.root / ".git").exists():
            return DONE
        return Found(State.CAN_DO, "Create a Git repository in this folder (git init).")

    def apply(self, answers: Mapping[str, str]) -> str:
        """Run git init."""
        try:
            git(self.context.root, "init", "-q", "-b", "main")
        except GitFailed as error:
            raise StepFailed(f"Git could not do it: {error}") from error
        return "Created a Git repository."
