"""Keeps files on a branch of their own, without touching the checked-out files."""

import subprocess
from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.core.constants import ACTIONS_BOT

# The commit's author and committer: GitHub's own Actions bot, not a person, the same for every
# project. The number is that account's GitHub user id; with it in the noreply address, GitHub
# shows the commit as the bot's. It gives no access: the push is allowed by the checkout's key.
ACTIONS_BOT_ID = 41898282
ADDRESS = f"{ACTIONS_BOT_ID}+{ACTIONS_BOT}@users.noreply.github.com"
# Set in the environment, because git takes a name from there before one from its settings.
IDENTITY = {
    "GIT_AUTHOR_NAME": ACTIONS_BOT,
    "GIT_AUTHOR_EMAIL": ADDRESS,
    "GIT_COMMITTER_NAME": ACTIONS_BOT,
    "GIT_COMMITTER_EMAIL": ADDRESS,
}


class PublishError(Exception):
    """The branch could not be read or written; the message carries git's own words."""


def publish_files(repo: Path, branch: str, files: dict[str, Path], message: str) -> bool:
    """Save the files to a branch and push it. False when nothing changed; the default branch and
    branches with other files are refused.
    """
    ref = f"refs/heads/{branch}"
    try:
        if ref == _default_ref(repo):
            raise PublishError(f"{branch} is the default branch; name a branch of its own")
        parent = ""
        if _exists(repo, ref):
            run_git(repo, "fetch", "--quiet", "--no-tags", "origin", ref)
            parent = run_git(repo, "rev-parse", "FETCH_HEAD").strip()
            names = run_git(repo, "ls-tree", "--name-only", "-z", parent).split("\0")
            others = sorted(set(names) - set(files) - {""})
            if others:
                raise PublishError(f"{branch} holds other files, such as {others[0]}")
        tree = _tree(repo, files)
        if parent and run_git(repo, "rev-parse", f"{parent}^{{tree}}").strip() == tree:
            return False
        parents = ("-p", parent) if parent else ()
        words = ("commit-tree", tree, *parents, "-m", message)
        commit = run_git(repo, *words, added_env=IDENTITY).strip()
        # Never forced, so a branch that moved in the meantime is refused, not overwritten.
        run_git(repo, "push", "--quiet", "origin", f"{commit}:{ref}")
    except subprocess.CalledProcessError as error:
        raise PublishError(str(error.stderr).strip()) from None
    return True


def _default_ref(repo: Path) -> str:
    """The full name of origin's default branch, or "" when origin does not say."""
    for line in run_git(repo, "ls-remote", "--symref", "origin", "HEAD").splitlines():
        if line.startswith("ref: "):
            return line.removeprefix("ref: ").split("\t")[0]
    return ""


def _exists(repo: Path, ref: str) -> bool:
    """Whether the remote has a branch with exactly this name."""
    listed = run_git(repo, "ls-remote", "origin", ref).splitlines()
    return any(line.split("\t")[-1] == ref for line in listed)


def _tree(repo: Path, files: dict[str, Path]) -> str:
    """Make git's listing of these files, storing each one unchanged."""
    entries = ""
    for name, path in sorted(files.items()):
        blob = run_git(repo, "hash-object", "-w", "--no-filters", str(path.resolve())).strip()
        entries += f"100644 blob {blob}\t{name}\n"
    result = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        ["git", "-C", str(repo), "mktree"],  # noqa: S607 (git from PATH)
        check=True,
        input=entries.encode(),
        capture_output=True,
    )
    return result.stdout.decode().strip()


def current_branch(repo: Path) -> str:
    """The name of the checked-out branch, or "" when no branch is."""
    return run_git(repo, "branch", "--show-current").strip()


def push_addresses(repo: Path) -> list[str]:
    """Where a push to origin would go, after git's own rewriting of addresses."""
    return run_git(repo, "remote", "get-url", "--push", "--all", "origin").splitlines()


def push_branch(repo: Path, branch: str, source: str = "") -> None:
    """Push the branch under its own name: no force, no tags and no other repositories."""
    words = ("push", "--quiet", "--no-follow-tags", "--no-recurse-submodules", "origin")
    run_git(repo, *words, f"{source or f'refs/heads/{branch}'}:refs/heads/{branch}")
