"""Keeps files on a branch of their own, without touching the working tree or the checked-out
branch.

Why git plumbing and not a checkout: the run's checkout stays on the default branch, and the
branch holds only the files given, with no history shared with the code.
"""

import subprocess
from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.core.constants import ACTIONS_BOT

# The commit's author and committer: GitHub's own Actions bot, not a person, the same for every
# project. The number is that account's GitHub user id; with it in the noreply address, GitHub
# shows the commit as the bot's. It gives no access: the push is allowed by the checkout's key.
ACTIONS_BOT_ID = 41898282
IDENTITY = (
    "-c",
    f"user.name={ACTIONS_BOT}",
    "-c",
    f"user.email={ACTIONS_BOT_ID}+{ACTIONS_BOT}@users.noreply.github.com",
)


class PublishError(Exception):
    """The branch could not be read or written; the message carries git's own words."""


def publish_files(repo: Path, branch: str, files: dict[str, Path], message: str) -> bool:
    """Commit files (name on the branch to file on disk) to branch on origin and push it.

    Returns False, with no commit, when the branch already holds exactly these files. Refuses the
    default branch and any branch holding other files: the commit holds only these files, so on
    such a branch it would remove everything else.

    How:
    1. ask origin which branch is its default and whether this one exists, and if so fetch its
       head to build on and look at what it holds;
    2. store each file as a git object and make a tree holding only them;
    3. if the head already has that tree, stop;
    4. commit the tree on top of the head (or with no parent, for a new branch) and push that
       commit. The push is never forced, so a branch that moved meanwhile is refused, not lost.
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
        commit = run_git(repo, *IDENTITY, "commit-tree", tree, *parents, "-m", message).strip()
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
    """Whether origin has exactly this branch.

    ls-remote also lists branches whose names only end in ref, so each name is compared whole.
    """
    listed = run_git(repo, "ls-remote", "origin", ref).splitlines()
    return any(line.split("\t")[-1] == ref for line in listed)


def _tree(repo: Path, files: dict[str, Path]) -> str:
    """The id of a git tree holding these files, each stored byte for byte.

    --no-filters keeps git from changing line endings. mktree reads the list from standard input,
    given as bytes so that Windows cannot add a carriage return to a file name.
    """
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
