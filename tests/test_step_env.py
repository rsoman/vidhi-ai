"""What a team run may reach: its environment and its command (spec 001 AC26, AC30; ADR 0001
section 6, ADR 0003).
"""

import json
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub
from vidhi.adapters.claude_cli import minimal_env
from vidhi.core.context import PrContext
from vidhi.core.project import load_project
from vidhi.services.run_step import ClaudeRun, run_step

FULL = {
    "PATH": "/usr/bin",
    "HOME": "/home/owner",
    "USERPROFILE": "C:\\Users\\owner",
    "SYSTEMROOT": "C:\\Windows",
    "TMP": "C:\\Temp",
    "LANG": "en_US.UTF-8",
    "GITHUB_TOKEN": "owner-token",
    "VIDHI_AGENT_TOKEN": "app-token",
    "CLAUDE_CODE_OAUTH_TOKEN": "claude-token",
    "VIDHI_AGENT_KEY": "pem contents",
    "VIDHI_AGENT_KEY_FILE": "C:\\keys\\agent.pem",
    "AWS_SECRET_ACCESS_KEY": "aws",
    "APPDATA": "C:\\Users\\owner\\AppData\\Roaming",
    "HARNESS_ROLE": "owner-left-this",
}
GH_CONFIG = Path("/isolated-gh")
# Stored sign-ins are out of reach: an empty GitHub CLI folder, and no git credential helper.
ISOLATION = {
    "GH_CONFIG_DIR": str(GH_CONFIG),
    "GIT_CONFIG_COUNT": "1",
    "GIT_CONFIG_KEY_0": "credential.helper",
    "GIT_CONFIG_VALUE_0": "",
}


@pytest.mark.spec001_AC26
def test_a_team_run_gets_only_the_basics_and_the_two_tokens() -> None:
    env = minimal_env(FULL, role="engineer", gh_config=GH_CONFIG)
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
        **ISOLATION,
    }


@pytest.mark.spec001_AC26
def test_the_agent_key_and_other_secrets_never_reach_a_team_run() -> None:
    env = minimal_env(FULL, role="engineer", gh_config=GH_CONFIG)
    for name in ("VIDHI_AGENT_KEY", "VIDHI_AGENT_KEY_FILE", "AWS_SECRET_ACCESS_KEY", "APPDATA"):
        assert name not in env
    assert "owner-token" not in env.values()


@pytest.mark.spec001_AC30
def test_the_role_comes_from_the_step_not_the_environment() -> None:
    assert minimal_env(FULL, role="qa", gh_config=GH_CONFIG)["HARNESS_ROLE"] == "qa"


@pytest.mark.spec001_AC26
def test_missing_basics_are_left_out_not_invented() -> None:
    assert minimal_env({"PATH": "/usr/bin"}, role="qa", gh_config=GH_CONFIG) == {
        "PATH": "/usr/bin",
        "HARNESS_ROLE": "qa",
        **ISOLATION,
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
        PrContext(load_project(git_repo), FakeGitHub(), frozenset(), frozenset({BOT})),
        ClaudeRun(claude),
    )
    (env,) = seen
    assert "VIDHI_AGENT_KEY" not in env
    assert env["HARNESS_ROLE"] == "lead-engineer"


@pytest.mark.spec001_AC10
def test_harness_step_refuses_to_run_without_the_generic_rules(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from vidhi.cli import step

    monkeypatch.chdir(git_repo)
    # The package now carries its own rules (port 7), so a lookup that finds none is simulated.
    monkeypatch.setattr(step, "generic_dir", lambda: None)
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setattr("sys.argv", ["harness-step", "review", "7"])
    with pytest.raises(SystemExit) as stop:
        step.main()
    assert stop.value.code == 2
    assert "generic rules" in capsys.readouterr().err


# Port 6 row 9: a team run gets an empty home folder of its own (spec 001 AC26), closing the gap
# that let git use the owner's SSH keys and .netrc. What a run still needs from the owner's home
# is named one by one, and git pushes with the agent App's token instead.
HOME = Path("/run-home")


def _git_settings(env: dict[str, str]) -> list[tuple[str, str]]:
    """The (key, value) pairs a run's env sets through GIT_CONFIG_COUNT, in order."""
    count = int(env["GIT_CONFIG_COUNT"])
    return [(env[f"GIT_CONFIG_KEY_{i}"], env[f"GIT_CONFIG_VALUE_{i}"]) for i in range(count)]


@pytest.mark.spec001_AC26
def test_a_team_run_gets_an_empty_home_of_its_own() -> None:
    """HOME and USERPROFILE point at the run's own folder, never the owner's."""
    env = minimal_env(FULL, role="engineer", gh_config=GH_CONFIG, home=HOME)
    assert env["HOME"] == str(HOME)
    assert env["USERPROFILE"] == str(HOME)


@pytest.mark.spec001_AC26
def test_claude_code_still_finds_its_settings_and_the_plugin() -> None:
    """Claude Code's own folder stays the owner's ~/.claude, where the vidhi plugin is installed."""
    env = minimal_env(FULL, role="engineer", gh_config=GH_CONFIG, home=HOME)
    assert env["CLAUDE_CONFIG_DIR"] == str(Path("/home/owner") / ".claude")


@pytest.mark.spec001_AC26
def test_a_claude_config_dir_the_owner_set_is_kept() -> None:
    """An owner who moved Claude Code's folder keeps it moved."""
    source = {**FULL, "CLAUDE_CONFIG_DIR": "/data/claude"}
    env = minimal_env(source, role="engineer", gh_config=GH_CONFIG, home=HOME)
    assert env["CLAUDE_CONFIG_DIR"] == "/data/claude"


@pytest.mark.spec001_AC26
def test_on_windows_the_owners_profile_names_claudes_folder() -> None:
    """Without HOME (Windows), ~/.claude is under USERPROFILE."""
    source = {k: v for k, v in FULL.items() if k != "HOME"}
    env = minimal_env(source, role="engineer", gh_config=GH_CONFIG, home=HOME)
    assert env["CLAUDE_CONFIG_DIR"] == str(Path("C:\\Users\\owner") / ".claude")


@pytest.mark.spec001_AC26
def test_git_commits_as_the_agent_app() -> None:
    """With no global git config, commits are signed with the App's bot name."""
    source = {**FULL, "VIDHI_AGENT_SLUG": "acme-team"}
    env = minimal_env(source, role="engineer", gh_config=GH_CONFIG, home=HOME)
    for name in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        assert env[name] == "acme-team[bot]"
    for name in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        assert env[name] == "acme-team[bot]@users.noreply.github.com"


@pytest.mark.spec001_AC26
def test_git_pushes_with_the_agent_token_and_never_stores_it() -> None:
    """Stored helpers are reset; the one helper added reads $GH_TOKEN when git asks, so the token
    itself is in no git setting. SSH remotes to GitHub go over HTTPS, since the run has no keys."""
    env = minimal_env(FULL, role="engineer", gh_config=GH_CONFIG, home=HOME)
    settings = _git_settings(env)
    assert settings[0] == ("credential.helper", "")
    helpers = [value for key, value in settings[1:] if key == "credential.helper"]
    assert len(helpers) == 1 and "$GH_TOKEN" in helpers[0]
    assert all("app-token" not in value for _, value in settings)
    assert ("url.https://github.com/.insteadOf", "git@github.com:") in settings
    assert ("url.https://github.com/.insteadOf", "ssh://git@github.com/") in settings


@pytest.mark.spec001_AC26
def test_real_git_reads_the_token_through_the_helper(git_repo: Path, tmp_path: Path) -> None:
    """`git credential fill` in a run's environment answers with the App token for github.com."""
    import subprocess

    home = tmp_path / "home"
    home.mkdir()
    env = minimal_env(FULL, role="engineer", gh_config=GH_CONFIG, home=home)
    answer = subprocess.run(
        ["git", "-C", str(git_repo), "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "username=x-access-token" in answer
    assert "password=app-token" in answer


@pytest.mark.spec001_AC26
def test_run_step_gives_claude_a_temporary_home(git_repo: Path) -> None:
    """The home folder exists while Claude runs and is removed afterwards."""
    seen: list[str] = []

    def claude(command: list[str], env: dict[str, str]) -> str:
        """Note the run's home and check it is an empty folder that exists."""
        seen.append(env["HOME"])
        assert Path(env["HOME"]).is_dir()
        assert not any(Path(env["HOME"]).iterdir())
        return json.dumps({"type": "result", "subtype": "success", "num_turns": 1})

    run_step(
        "review",
        7,
        PrContext(load_project(git_repo), FakeGitHub(), frozenset(), frozenset({BOT})),
        ClaudeRun(claude),
    )
    (home,) = seen
    assert home != str(Path.home())
    assert not Path(home).exists()
