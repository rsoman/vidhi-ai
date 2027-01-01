"""Builds the setup pull request's changes on a throwaway copy of GitHub's default branch."""

import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git_publish import git
from vidhi.core.project import SETTINGS_FILE, load_project
from vidhi.core.toml_text import Setting
from vidhi.services.doctor import check_project
from vidhi.services.guided_setup.context import SETTINGS, Context
from vidhi.services.guided_setup.settings_answers import answers_for
from vidhi.services.history_search import search_history
from vidhi.services.images import missing_images, write_setting
from vidhi.services.setup_files import FileChange, SetupError, plan_files, write_files


@dataclass(frozen=True)
class Built:
    """The changes as they are shown: the commit they are built on and each file's new bytes."""

    base: str
    files: Mapping[str, bytes]
    merged: tuple[str, ...]
    settings: str
    said: str

    def shown(self) -> str:
        """The text the owner sees before saying yes."""
        lines = [self.said] if self.said else []
        lines.append(
            f"Open a pull request with these changes, on a new branch from commit {self.base[:10]}:"
        )
        lines += [f"  {name}" for name in self.files]
        lines.append("Your own folder is not changed. Unpushed and uncommitted work is not in it.")
        lines += self.merged
        lines.append(f"\n{SETTINGS}:\n{self.settings}")
        return "\n".join(lines)


def copy_default_branch(context: Context, folder: Path) -> str:
    """Put a fresh copy of GitHub's default branch in the folder and give its commit."""
    url = context.remote_url(context.repository)
    git(folder, "clone", "-q", "--depth", "1", url, ".")
    return git(folder, "rev-parse", "HEAD").strip()


class ChangeBuilder:
    """Writes the harness's files in a copy, checks them and keeps the result."""

    def __init__(self, context: Context) -> None:
        """Keep what building needs."""
        self.context = context

    def build(self, answers: Mapping[str, str]) -> Built:
        """Build the changes, or raise SetupError saying why they cannot be offered."""
        with tempfile.TemporaryDirectory(prefix="vidhi-setup-") as folder:
            root = Path(folder)
            base = copy_default_branch(self.context, root)
            changes, said = self._write(root, answers)
            self._check(root)
            files = self._commit(root, changes)
            merged = tuple(f"\n{c.path}:\n{c.content}" for c in changes if c.action == "merge")
            settings = (root / SETTINGS_FILE).read_text(encoding="utf-8")
        return Built(base, files, merged, settings, said)

    def _write(self, root: Path, answers: Mapping[str, str]) -> tuple[list[FileChange], str]:
        """The harness's files and the settings, and what naming the images said."""
        context = self.context
        given = answers_for(context, root, context.repository, answers)
        changes = plan_files(root, context.template_dir, given, context.version)
        write_files(root, changes)
        image = answers.get("image", "none").strip()
        said = context.images(root, image).strip() if image.lower() != "none" else ""
        if answers.get("plan") == "private":
            write_setting(root, Setting("project", "branch_rules", "off"))
        return changes, said

    def _commit(self, root: Path, changes: list[FileChange]) -> dict[str, bytes]:
        """Commit the changes in the copy, search them and give each changed file's bytes."""
        # Forced, so a project that ignores one of these folders still gets the files.
        git(root, "add", "-f", "--", *[c.path for c in changes if c.action != "keep"])
        git(root, "commit", "-q", "-m", "Set up vidhi")
        if search_history(root, "HEAD~1..HEAD"):
            raise SetupError("The setup changes hold something that looks like a key.")
        names = git(root, "diff", "--name-only", "HEAD~1").split()
        return {name: (root / name).read_bytes() for name in names}

    def _check(self, root: Path) -> None:
        """Stop on what the health check says, leaving out a test image still to be named."""
        problems = check_project(
            root, generic_dir=self.context.rules_dir, running_version=self.context.version
        )
        images = missing_images(root, load_project(root))
        problems = [p for p in problems if p not in images and "no default image" not in p]
        if problems:
            raise SetupError("\n".join(problems))
