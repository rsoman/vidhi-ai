"""Run inside the team's container: writes the step's branch and new commits into one file.

python -m vidhi.adapters.box_bundle <file> [branch]
"""

import sys
from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.adapters.git_branch import current_branch
from vidhi.adapters.git_bundle import make_bundle


def main() -> None:
    """Bundle the named branch, or where the clone is when none is named. The file holds one
    line with the branch and commit, then the bundle."""
    out, branch = Path(sys.argv[1]), sys.argv[2]
    repo = Path.cwd()
    branch = branch or _left_with_work(repo)
    if branch:
        # Only where HEAD points is changed, so the files stay as the team left them.
        run_git(repo, "symbolic-ref", "HEAD", f"refs/heads/{branch}")
    name, head, bundle = make_bundle(repo)
    out.write_bytes(f"{name} {head}\n".encode() + bundle)


def _left_with_work(repo: Path) -> str:
    """The branch that holds new commits when the clone's own holds none, or nothing. Several
    such branches end the program with their names."""
    listed = run_git(repo, "for-each-ref", "--format=%(refname:short)", "refs/heads")
    ahead = [
        name
        for name in listed.split()
        if run_git(repo, "rev-list", "-n", "1", f"refs/heads/{name}", "--not", "--remotes")
    ]
    if current_branch(repo) in ahead or not ahead:
        return ""
    if len(ahead) > 1:
        sys.exit(f"The team left new commits on several branches: {', '.join(ahead)}.")
    return ahead[0]


if __name__ == "__main__":
    main()
