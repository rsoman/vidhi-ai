"""The step for the setup pull request, built on a copy of GitHub's default branch."""

import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.git_publish import GitFailed, git, push
from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import DONE, Found, Question, State, StepFailed
from vidhi.core.project import SETTINGS_FILE, ProjectConfigError, load_project
from vidhi.core.toml_text import Setting
from vidhi.services.doctor import check_project
from vidhi.services.guided_setup.context import NOT_FOUND, SETTINGS, Context
from vidhi.services.guided_setup.pulls import open_setup_pull
from vidhi.services.guided_setup.settings_answers import answers_for, questions, wrong_stack
from vidhi.services.history_search import search_history
from vidhi.services.images import missing_images, write_setting
from vidhi.services.setup_files import SetupError, plan_files, write_files

BRANCH = "vidhi-setup"


class PullRequestStep:
    """The harness's files on the default branch, brought by a pull request."""

    id = "setup-pull-request"
    title = "setup pull request"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context
        # The changed files as they were shown, which is what the pull request gets.
        self.shown: dict[str, bytes] = {}

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when merged, listed while open. Else ask, then show what the pull request
        brings."""
        repository = self.context.repository
        result = self.context.gh.api("GET", f"repos/{repository}/contents/{SETTINGS}")
        if result.ok:
            return DONE
        if result.status != NOT_FOUND:
            return Found(State.OWNER, f"Could not read {repository}: {reason(result)}")
        try:
            pull = open_setup_pull(self.context)
            if pull:
                return Found(State.LEFT, f"Review and merge the setup pull request: {pull.url}.")
            asked = self._ask(answers)
            if asked:
                return asked
            return Found(State.CAN_DO, self._build(answers))
        except (SetupError, GitFailed, ProjectConfigError, OSError) as error:
            return Found(State.OWNER, str(error))

    def apply(self, answers: Mapping[str, str]) -> str:
        """Push the changes that were shown and open the pull request."""
        repository = self.context.repository
        try:
            with tempfile.TemporaryDirectory(prefix="vidhi-setup-") as folder:
                root = self._copy(Path(folder), repository)
                for name, content in self.shown.items():
                    (root / name).parent.mkdir(parents=True, exist_ok=True)
                    (root / name).write_bytes(content)
                git(root, "add", "-A", "-f", "--", *self.shown)
                git(root, "commit", "-q", "-m", "Set up vidhi")
                branch = self._free_branch(root, repository)
                push(root, self.context.remote_url(repository), "HEAD", branch)
        except (GitFailed, OSError) as error:
            raise StepFailed(f"Git could not push the setup branch: {error}") from error
        return self._open(repository, branch)

    def _copy(self, folder: Path, repository: str) -> Path:
        """A fresh copy of GitHub's default branch."""
        git(folder, "clone", "-q", "--depth", "1", self.context.remote_url(repository), ".")
        return folder

    def _open(self, repository: str, branch: str) -> str:
        """Open the pull request."""
        made = self.context.gh.api(
            "POST",
            f"repos/{repository}/pulls",
            {
                "title": "Set up vidhi",
                "head": branch,
                "base": self._default_branch(repository),
                "body": "Adds the harness's files. Review and merge.",
            },
        )
        if not made.ok:
            raise StepFailed(f"GitHub refused the pull request: {reason(made)}")
        return f"Opened {cast(dict[str, Any], made.data).get('html_url', '')}"

    def _ask(self, answers: Mapping[str, str]) -> Found | None:
        """The questions for the settings, until each has a usable answer."""
        wanted = questions(self.context)
        image = Question("image", "Test image (an official image, or none)", self._image(answers))
        wanted = (*wanted, image)
        wrong = wrong_stack(self.context, answers)
        if not wrong and all(question.key in answers for question in wanted):
            return None
        text = f"Setup adds the harness's files in a pull request.\n{wrong}".rstrip()
        return Found(State.ASK, text, wanted)

    def _image(self, answers: Mapping[str, str]) -> str:
        """The image to suggest for the chosen or found stack."""
        node = "typescript-react" in answers.get("stack", "")
        return "node:24" if node else "python:3.13"

    def _build(self, answers: Mapping[str, str]) -> str:
        """Make the changes in a throwaway copy, search them and say what they are."""
        repository = self.context.repository
        with tempfile.TemporaryDirectory(prefix="vidhi-setup-") as folder:
            root = self._copy(Path(folder), repository)
            changes = plan_files(
                root,
                self.context.template_dir,
                answers_for(self.context, root, repository, answers),
                self.context.version,
            )
            write_files(root, changes)
            said = ""
            if answers.get("image", "none").strip().lower() != "none":
                said = self.context.images(root, answers["image"].strip())
            if answers.get("plan") == "private":
                write_setting(root, Setting("project", "branch_rules", "off"))
            self._check(root)
            # Forced, so a project that ignores one of these folders still gets the files.
            planned = [change.path for change in changes if change.action != "keep"]
            git(root, "add", "-f", "--", *planned)
            git(root, "commit", "-q", "-m", "Set up vidhi")
            if search_history(root, "HEAD~1..HEAD"):
                raise SetupError("The setup changes hold something that looks like a key.")
            names = git(root, "diff", "--name-only", "HEAD~1").split()
            self.shown = {name: (root / name).read_bytes() for name in names}
            settings = (root / SETTINGS_FILE).read_text(encoding="utf-8")
        lines = [said.strip()] if said.strip() else []
        lines.append("Open a pull request with these changes, on a new branch:")
        lines += [f"  {name}" for name in names]
        lines.append("Your own folder is not changed. Unpushed and uncommitted work is not in it.")
        for change in changes:
            if change.action == "merge":
                lines.append(f"\n{change.path}:\n{change.content}")
        lines.append(f"\n{SETTINGS}:\n{settings}")
        return "\n".join(lines)

    def _check(self, root: Path) -> None:
        """Stop on what the health check says, leaving out a test image still to be named."""
        problems = check_project(
            root, generic_dir=self.context.rules_dir, running_version=self.context.version
        )
        images = missing_images(root, load_project(root))
        problems = [p for p in problems if p not in images and "no default image" not in p]
        if problems:
            raise SetupError("\n".join(problems))

    def _default_branch(self, repository: str) -> str:
        """The repository's default branch."""
        repo = self.context.gh.api("GET", f"repos/{repository}")
        return str(cast(dict[str, Any], repo.data).get("default_branch", "main"))

    def _free_branch(self, root: Path, repository: str) -> str:
        """A branch name GitHub does not have yet, so no branch is written over."""
        listed = git(root, "ls-remote", "--heads", self.context.remote_url(repository))
        taken = {line.split("refs/heads/")[-1] for line in listed.splitlines()}
        number, name = 1, BRANCH
        while name in taken:
            number += 1
            name = f"{BRANCH}-{number}"
        return name
