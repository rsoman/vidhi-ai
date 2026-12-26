"""Carries commits from the container's clone to the harness's own checkout."""

import os
import shutil
import subprocess
import tempfile
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from pathlib import Path

from vidhi.adapters.git import NO_HOOKS, add_worktree, commit_id, run_git
from vidhi.adapters.git_branch import current_branch

SETTINGS_FOLDER = ".harness"
# How a git bundle file begins. Other files git would read as a pointer to a repository.
BUNDLE_STARTS = (b"# v2 git bundle\n", b"# v3 git bundle\n")


def quiet_git(repo: Path, env: Mapping[str, str]) -> dict[str, str]:
    """Git settings, as variables added to env, under which git starts no hook and no filter for
    the files it handles."""
    pairs = [("core.hooksPath", os.devnull), ("core.fsmonitor", "false")]
    try:
        names = run_git(repo, "config", "--name-only", "--get-regexp", "^filter[.]")
    except subprocess.CalledProcessError:
        # Git answers with a failure when no filter is set up.
        names = ""
    for filtered in sorted({name.rsplit(".", 1)[0] for name in names.splitlines()}):
        pairs += [(f"{filtered}.{key}", "") for key in ("smudge", "clean", "process")]
        pairs.append((f"{filtered}.required", "false"))
    first = int(env.get("GIT_CONFIG_COUNT") or 0)
    added = {"GIT_CONFIG_COUNT": str(first + len(pairs))}
    for number, (key, value) in enumerate(pairs, start=first):
        added |= {f"GIT_CONFIG_KEY_{number}": key, f"GIT_CONFIG_VALUE_{number}": value}
    return added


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


def take_bundle(repo: Path, bundle: bytes, env: dict[str, str] | None = None) -> None:
    """Add a bundle's commits to the checkout, asking the server first for any they build on."""
    if not bundle.startswith(BUNDLE_STARTS):
        raise ValueError("The commits sent are not a git bundle.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "bundle"
        path.write_bytes(bundle)
        words = (*NO_HOOKS, "fetch", "--quiet", "--no-tags", str(path), "HEAD")
        try:
            run_git(repo, *words, added_env=env)
        except subprocess.CalledProcessError:
            fetch = (*NO_HOOKS, "fetch", "--quiet", "--no-tags", "origin")
            run_git(repo, *fetch, added_env=env)
            run_git(repo, *words, added_env=env)


@contextmanager
def work_copy(
    repo: Path, head: str, settings_commit: str, env: dict[str, str] | None = None
) -> Generator[Path]:
    """A second copy of the code at a commit, with the settings of another commit, removed
    afterwards."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "work"
        add_worktree(repo, copy, head, env)
        try:
            settings = copy / SETTINGS_FOLDER
            # The team's own settings are taken away first, whatever they are.
            if settings.is_symlink() or settings.is_file():
                settings.unlink()
            elif settings.exists():
                shutil.rmtree(settings)
            words = ("checkout", "-q", settings_commit, "--", SETTINGS_FOLDER)
            run_git(copy, *NO_HOOKS, *words, added_env=env)
            yield copy
        finally:
            run_git(repo, "worktree", "remove", "--force", str(copy))
