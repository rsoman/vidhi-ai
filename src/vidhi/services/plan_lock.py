"""Keeps the tests step from pushing a change to the approved plan."""

import subprocess
from collections.abc import Mapping
from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.core.constants import APPROVED_PLAN_VARIABLE
from vidhi.services.plan_refusal import PLANS_FOLDER

REFUSED = (
    "The push is refused: the tests step cannot change the approved plan. Report what is wrong "
    "with it instead."
)


def refusal(root: Path, env: Mapping[str, str]) -> str:
    """Why the commits here may not be pushed, or "" when they leave the approved plan alone."""
    locked = env.get(APPROVED_PLAN_VARIABLE, "").split()
    if not locked:
        return ""
    commit, paths = locked[0], locked[1:] or [PLANS_FOLDER]
    try:
        changed = run_git(root, "diff", "--name-only", commit, "HEAD", "--", *paths)
    except subprocess.CalledProcessError:
        # What cannot be compared is not pushed.
        return REFUSED
    return REFUSED if changed.strip() else ""
