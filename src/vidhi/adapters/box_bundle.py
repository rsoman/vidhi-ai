"""Run inside the team's container: writes the step's branch and new commits into one file.

python -m vidhi.adapters.box_bundle <file> [branch]
"""

import base64
import json
import sys
from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.adapters.git_bundle import make_bundle


def main() -> None:
    """Bundle the named branch, or the checked-out commit when none is named."""
    out, branch = Path(sys.argv[1]), sys.argv[2]
    repo = Path.cwd()
    if branch:
        # Only where HEAD points is changed, so the files stay as the team left them.
        run_git(repo, "symbolic-ref", "HEAD", f"refs/heads/{branch}")
    _, head, bundle = make_bundle(repo)
    out.write_text(json.dumps({"head": head, "bundle": base64.b64encode(bundle).decode()}))


if __name__ == "__main__":
    main()
