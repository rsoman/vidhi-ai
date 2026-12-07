"""What a team run may reach: its environment and its command (spec 001 AC26, AC30; ADR 0001
sections 2 and 6).
"""

import json
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub
from vidhi.project import load_project
from vidhi.step import minimal_env, run_step

FULL = {
    "PATH": "/usr/bin",
    "HOME": "/home/owner",
    "USERPROFILE": "C:\\Users\\owner",
    "SYSTEMROOT": "C:\\Windows",
    "TMP": "C:\\Temp",
    "LANG": "en_US.UTF-8",
    "GITHUB_TOKEN": "app-token",
    "CLAUDE_CODE_OAUTH_TOKEN": "claude-token",
    "VIDHI_AGENT_KEY": "pem contents",
    "VIDHI_AGENT_KEY_FILE": "C:\\keys\\agent.pem",
    "AWS_SECRET_ACCESS_KEY": "aws",
    "APPDATA": "C:\\Users\\owner\\AppData\\Roaming",
    "HARNESS_ROLE": "owner-left-this",
}


@pytest.mark.spec001_AC26
def test_a_team_run_gets_only_the_basics_and_the_two_tokens() -> None:
    env = minimal_env(FULL, role="engineer")
    assert env == {
        "PATH": "/usr/bin",
        "HOME": "/home/owner",
        "USERPROFILE": "C:\\Users\\owner",
        "SYSTEMROOT": "C:\\Windows",
        "TMP": "C:\\Temp",
        "LANG": "en_US.UTF-8",
        "GH_TOKEN": "app-token",
        "CLAUDE_CODE_OAUTH_TOKEN": "claude-token",
        "HARNESS_ROLE": "engineer",
    }


@pytest.mark.spec001_AC26
def test_the_agent_key_and_other_secrets_never_reach_a_team_run() -> None:
    env = minimal_env(FULL, role="engineer")
    for name in ("VIDHI_AGENT_KEY", "VIDHI_AGENT_KEY_FILE", "AWS_SECRET_ACCESS_KEY", "APPDATA"):
        assert name not in env


@pytest.mark.spec001_AC30
def test_the_role_comes_from_the_step_not_the_environment() -> None:
    assert minimal_env(FULL, role="qa")["HARNESS_ROLE"] == "qa"


@pytest.mark.spec001_AC26
def test_missing_basics_are_left_out_not_invented() -> None:
    assert minimal_env({"PATH": "/usr/bin"}, role="qa") == {
        "PATH": "/usr/bin",
        "HARNESS_ROLE": "qa",
    }


@pytest.mark.spec001_AC26
def test_run_step_hands_claude_the_minimal_environment(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VIDHI_AGENT_KEY", "pem contents")
    monkeypatch.setenv("HARNESS_ROLE", "owner-left-this")
    seen: list[dict[str, str]] = []

    def claude(command: list[str], env: dict[str, str]) -> str:
        seen.append(env)
        return json.dumps({"type": "result", "subtype": "success", "num_turns": 1})

    run_step(
        "review",
        7,
        project=load_project(git_repo),
        github=FakeGitHub(),
        claude=claude,
        trusted=frozenset({BOT}),
    )
    (env,) = seen
    assert "VIDHI_AGENT_KEY" not in env
    assert env["HARNESS_ROLE"] == "lead-engineer"
