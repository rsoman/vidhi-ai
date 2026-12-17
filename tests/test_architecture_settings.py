"""The settings check of the architecture review: a missing value is named, never a GitHub error
(spec 014)."""

import re
import sys
from pathlib import Path

import pytest

from vidhi.cli import architecture_review as command
from vidhi.services.architecture_settings import missing_settings

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = (ROOT / ".github" / "workflows" / "architecture.yml").read_text(encoding="utf-8")
ALL = {
    "HARNESS_OWNER": "owner",
    "VIDHI_AGENT_APP_ID": "123",
    "VIDHI_AGENT_KEY": "pem",
    "CLAUDE_CODE_OAUTH_TOKEN": "tok",
}


@pytest.mark.spec014_AC1
def test_nothing_missing_means_no_problem() -> None:
    assert missing_settings(ALL, claude=True) == []


@pytest.mark.spec014_AC1
def test_each_missing_value_is_named_by_kind_and_name_only() -> None:
    found = missing_settings({"VIDHI_AGENT_KEY": "secret-value"}, claude=True)
    assert found == [
        "variable HARNESS_OWNER",
        "variable VIDHI_AGENT_APP_ID",
        "secret CLAUDE_CODE_OAUTH_TOKEN",
    ]
    assert "secret-value" not in " ".join(found)


def test_the_claude_token_is_asked_for_only_where_claude_runs() -> None:
    env = {k: v for k, v in ALL.items() if k != "CLAUDE_CODE_OAUTH_TOKEN"}
    assert missing_settings(env, claude=False) == []
    assert missing_settings(env, claude=True) == ["secret CLAUDE_CODE_OAUTH_TOKEN"]


def test_spaces_do_not_count_and_the_app_id_must_be_digits() -> None:
    found = missing_settings(
        {**ALL, "HARNESS_OWNER": "  ", "VIDHI_AGENT_APP_ID": "abc"}, claude=False
    )
    assert found == [
        "variable HARNESS_OWNER",
        "variable VIDHI_AGENT_APP_ID (must be the App's numeric ID)",
    ]


def run(monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    monkeypatch.setattr(sys, "argv", ["harness-architecture-review", "settings", *args])
    with pytest.raises(SystemExit) as stop:
        command.main()
    return int(stop.value.code or 0)


@pytest.fixture
def bare(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for name in ALL:
        monkeypatch.delenv(name, raising=False)
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    return out


def test_the_hard_check_fails_and_names_what_is_missing(
    bare: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(monkeypatch) == 1
    err = capsys.readouterr().err
    assert "VIDHI_AGENT_KEY" in err
    assert "setup-guide" in err
    assert "ready=false" in bare.read_text(encoding="utf-8")


def test_the_soft_check_says_so_and_lets_the_job_skip_its_work(
    bare: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(monkeypatch, "--soft") == 0
    assert "skipped" in capsys.readouterr().out
    assert "ready=false" in bare.read_text(encoding="utf-8")


def test_a_complete_setup_is_ready(bare: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in ALL.items():
        monkeypatch.setenv(name, value)
    assert run(monkeypatch, "--claude") == 0
    assert "ready=true" in bare.read_text(encoding="utf-8")


def job(name: str) -> str:
    """The text of one job in the workflow."""
    match = re.search(rf"^  {name}:\n(.*?)(?=^  \w[\w-]*:\n|\Z)", WORKFLOW, re.S | re.M)
    assert match, name
    return match.group(0)


@pytest.mark.spec014_AC1
@pytest.mark.parametrize("name", ["review", "cleanup", "raise", "remind"])
def test_every_job_checks_its_settings_before_it_uses_the_agent_key(name: str) -> None:
    text = job(name)
    assert "harness-architecture-review settings" in text
    assert text.index("harness-architecture-review settings") < text.index(
        "create-github-app-token"
    )


def test_the_review_job_stops_on_a_missing_setting_and_the_others_skip_quietly() -> None:
    assert "settings --claude\n" in job("review") or "settings --claude" in job("review")
    assert "--soft" not in job("review")
    for name in ("cleanup", "raise", "remind"):
        assert "--soft" in job(name)
        assert "steps.settings.outputs.ready == 'true'" in job(name)
