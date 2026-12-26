"""Carries commits from the container's clone to the harness's own checkout."""

import shutil
import subprocess
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from vidhi.adapters.git import NO_HOOKS, add_worktree, commit_id, run_git
from vidhi.adapters.git_branch import current_branch

SETTINGS_FOLDER = ".harness"


def make_bundle(repo: Path) -> tuple[str, str, bytes]:
    """The clone's branch, its newest commit, and a bundle of the commits the server does not
    have, which is empty when there are none."""
    branch, head = current_branch(repo), commit_id(repo, "HEAD")
    if not run_git(repo, "rev-list", "-n", "1", "HEAD", "--not", "--remotes").strip():
        return branch, head, b""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "bundle"
        run_git(repo, "bundle", "create", str(path), "HEAD", "--not", "--remotes")
        return branch, head, path.read_bytes()


def take_bundle(repo: Path, bundle: bytes) -> None:
    """Add a bundle's commits to the checkout, asking the server first for any they build on."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "bundle"
        path.write_bytes(bundle)
        words = (*NO_HOOKS, "fetch", "--quiet", "--no-tags", str(path), "HEAD")
        try:
            run_git(repo, *words)
        except subprocess.CalledProcessError:
            run_git(repo, *NO_HOOKS, "fetch", "--quiet", "--no-tags", "origin")
            run_git(repo, *words)


@contextmanager
def work_copy(repo: Path, head: str, settings_commit: str) -> Generator[Path]:
    """A second copy of the code at a commit, with the settings of another commit, removed
    afterwards."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "work"
        add_worktree(repo, copy, head)
        try:
            settings = copy / SETTINGS_FOLDER
            # The team's own settings are taken away first, whatever they are.
            if settings.is_symlink() or settings.is_file():
                settings.unlink()
            elif settings.exists():
                shutil.rmtree(settings)
            run_git(copy, *NO_HOOKS, "checkout", "-q", settings_commit, "--", SETTINGS_FOLDER)
            yield copy
        finally:
            run_git(repo, "worktree", "remove", "--force", str(copy))
