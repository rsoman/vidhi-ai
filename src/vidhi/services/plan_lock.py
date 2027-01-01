"""Keeps the tests step from pushing a change to the approved plan."""

import subprocess
from collections.abc import Mapping
from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.config.env import settings_folder
from vidhi.core.constants import APPROVED_PLAN_VARIABLE, LOCKED_SPECS_VARIABLE, REDO_VARIABLE
from vidhi.core.project import load_project
from vidhi.core.replan import read_redo
from vidhi.services.plan_refusal import PLANS_FOLDER
from vidhi.services.test_guard import check_tests

REFUSED = (
    "The push is refused: the tests step cannot change the approved plan. Report what is wrong "
    "with it instead."
)
BUILD_REFUSED = (
    "The push is refused: building cannot change the spec or the approved plan. Report the gap "
    "instead."
)


def refusal(root: Path, env: Mapping[str, str]) -> str:
    """Why the commits here may not be pushed, or "" when they change nothing that is locked."""
    return _locked_files(root, env) or _tests_changed(root, env)


def _tests_changed(root: Path, env: Mapping[str, str]) -> str:
    """During a redo of tests, why a frozen test not in the list may not change."""
    redo = read_redo(env.get(REDO_VARIABLE, ""))
    if redo is None or "*" in redo.allowed:
        return ""
    project = load_project(root, settings=settings_folder(root))
    result = check_tests(
        root,
        project,
        freeze=redo.freeze,
        head="HEAD",
        allowed=False,
        excused=redo.allowed,
        base=redo.base,
    )
    if result.passed:
        return ""
    return f"The push is refused: {result.message} Ask to change one with harness-test-dispute."


def _locked_files(root: Path, env: Mapping[str, str]) -> str:
    """Why the locked plan, and while building the spec, may not be changed."""
    commit = env.get(APPROVED_PLAN_VARIABLE, "")
    if not commit:
        return ""
    building = bool(env.get(LOCKED_SPECS_VARIABLE))
    folders = (PLANS_FOLDER, "specs") if building else (PLANS_FOLDER,)
    refused = BUILD_REFUSED if building else REFUSED
    try:
        changed = run_git(root, "diff", "--name-only", commit, "HEAD", "--", *folders)
    except subprocess.CalledProcessError:
        # What cannot be compared is not pushed.
        return refused
    return refused if changed.strip() else ""
