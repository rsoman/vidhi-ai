"""Unit tests for the shell-command side of the guard (spec 002 AC29)."""

from pathlib import Path

import pytest

from vidhi.core.guard import decide
from vidhi.core.project import load_project


@pytest.mark.parametrize(
    "command",
    [
        "uv run harness-ledger add 7",
        "git status",
        "cd backend && uv run pytest",
        "grep -rn TODO .claude/agents",
        "ls harness/src",
        "uv run pytest 2>&1 | tail -3",
    ],
)
def test_everyday_commands_are_allowed(example_repo: Path, command: str) -> None:
    decision = decide("engineer", "Bash", {"command": command}, load_project(example_repo))
    assert decision.allowed, decision.reason


@pytest.mark.parametrize(
    "command",
    [
        "git checkout -- harness/src/harness/guard.py",
        "cat x > CLAUDE.md",
        "cp evil.toml .harness/project.toml",
        "sed -i s/a/b/ .github/workflows/ci.yml",
        # A read-only first word must not hide a write behind another separator (review of #60).
        "ls\nrm harness/x",
        "ls & rm harness/x",
        "cat a $(rm harness/x)",
        "ls `rm harness/x`",
        "cd harness\nrm x",
        # Redirect operators that contain & or | (second review of #60).
        "echo hi >& harness/x",
        "echo hi >| harness/x",
        "printf x >&.harness/project.toml",
        "echo hi &> harness/x",
        "echo hi &>> harness/x",
    ],
)
def test_writes_into_protected_paths_are_blocked(example_repo: Path, command: str) -> None:
    decision = decide("engineer", "Bash", {"command": command}, load_project(example_repo))
    assert not decision.allowed


def test_command_substitution_is_blocked_even_without_a_protected_path(example_repo: Path) -> None:
    decision = decide("engineer", "Bash", {"command": "echo $(whoami)"}, load_project(example_repo))
    assert not decision.allowed
