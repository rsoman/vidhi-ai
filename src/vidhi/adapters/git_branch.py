"""Keeps files on a branch of their own, without touching the working tree or the checked-out
branch.

Why git plumbing and not a checkout: the run's checkout stays on the default branch, and the
branch holds only the files given, with no history shared with the code.
"""

import subprocess
from pathlib import Path

from vidhi.adapters.git import run_git

# The commit's author and committer: the account GitHub shows for a workflow's own commits.
IDENTITY = (
    "-c",
    "user.name=github-actions[bot]",
    "-c",
    "user.email=41898282+github-actions[bot]@users.noreply.github.com",
)


class PublishError(Exception):
    """The branch could not be read or written; the message carries git's own words."""


def publish_files(repo: Path, branch: str, files: dict[str, Path], message: str) -> bool:
    """Commit files (name on the branch to file on disk) to branch on origin and push it.

    Returns False, with no commit, when the branch already holds exactly these files.

    How:
    1. ask origin whether the branch exists, and if so fetch its head to build on;
    2. store each file as a git object and make a tree holding only them;
    3. if the head already has that tree, stop;
    4. commit the tree on top of the head (or with no parent, for a new branch) and push that
       commit. The push is never forced, so a branch that moved meanwhile is refused, not lost.
    """
    ref = f"refs/heads/{branch}"
    try:
        parent = ""
        if run_git(repo, "ls-remote", "origin", ref).strip():
            run_git(repo, "fetch", "--quiet", "--no-tags", "origin", ref)
            parent = run_git(repo, "rev-parse", "FETCH_HEAD").strip()
        tree = _tree(repo, files)
        if parent and run_git(repo, "rev-parse", f"{parent}^{{tree}}").strip() == tree:
            return False
        parents = ("-p", parent) if parent else ()
        commit = run_git(repo, *IDENTITY, "commit-tree", tree, *parents, "-m", message).strip()
        run_git(repo, "push", "--quiet", "origin", f"{commit}:{ref}")
    except subprocess.CalledProcessError as error:
        raise PublishError(str(error.stderr).strip()) from None
    return True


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
