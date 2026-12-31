"""The step for an empty folder: a Git repository holding the harness's files."""

from collections.abc import Mapping
from typing import Any, cast

from vidhi.adapters.git_publish import GitFailed, git
from vidhi.core.guided_setup import Found, Question, State, StepFailed
from vidhi.core.project import SETTINGS_FILE
from vidhi.services.guided_setup.context import Context
from vidhi.services.guided_setup.settings_answers import answers_for
from vidhi.services.setup_files import FileChange, SetupError, plan_files, write_files

DEFAULT_IMAGE = "python:3.13"


class NewFilesStep:
    """The first files of a new project. No tech stack is asked for."""

    id = "new-files"
    title = "project files"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Ask the repository's name, then show what will be written."""
        name = self.context.repository or answers.get("name", "").strip()
        taken = not self.context.repository and name and self._taken(name)
        if not name or taken:
            question = Question("name", "Name of the new GitHub repository")
            return Found(
                State.ASK, "Stack: not set yet. It is chosen after the requirements.", (question,)
            )
        try:
            changes = self._changes(name)
        except SetupError as error:
            return Found(State.OWNER, str(error))
        lines = [
            "Stack: not set yet. It is chosen after the requirements.",
            "Create a Git repository here with these files:",
            *(f"  {change.path}" for change in changes),
            f"Test image: {DEFAULT_IMAGE}",
        ]
        settings = next(c for c in changes if c.path == SETTINGS_FILE.as_posix())
        return Found(State.CAN_DO, "\n".join([*lines, "", f"{settings.path}:", settings.content]))

    def apply(self, answers: Mapping[str, str]) -> str:
        """Write the files and the default test image, and commit them."""
        root = self.context.root
        try:
            if not (root / ".git").exists():
                git(root, "init", "-q", "-b", "main")
            name = self.context.repository or answers.get("name", "").strip()
            written = write_files(root, self._changes(name))
            said = self.context.images(root, DEFAULT_IMAGE)
            git(root, "add", "-A", "-f", "--", *written)
            git(root, "commit", "-q", "-m", "Set up vidhi")
        except (GitFailed, SetupError, OSError) as error:
            raise StepFailed(str(error)) from error
        return f"Wrote {len(written)} files.\n{said}".rstrip()

    def _taken(self, name: str) -> bool:
        """Whether a repository of this name already has commits."""
        repository = self._full_name(name)
        return self.context.gh.api("GET", f"repos/{repository}/commits?per_page=1").ok

    def _full_name(self, name: str) -> str:
        """owner/name, with the signed-in person as owner when none is given."""
        if "/" in name:
            return name
        user = self.context.gh.api("GET", "user")
        data = cast(dict[str, Any], user.data) if user.ok else {}
        return f"{data.get('login', '')}/{name}"

    def _changes(self, name: str) -> list[FileChange]:
        """The files of the template for this repository."""
        repository = self._full_name(name)
        return plan_files(
            self.context.root,
            self.context.template_dir,
            answers_for(self.context, self.context.root, repository, {}),
            self.context.version,
        )
