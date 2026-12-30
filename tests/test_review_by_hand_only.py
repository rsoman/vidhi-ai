"""The architecture review runs only when an approver starts it (spec 033)."""

import shutil
import sys
from pathlib import Path

import pytest

from vidhi.cli import architecture_review as command
from vidhi.core.project import load_project
from vidhi.services.doctor import diagnose

from .conftest import name_default_image, write_settings

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "architecture.yml"
CALLERS = (
    ROOT / "project-template" / ".github" / "workflows" / "vidhi-architecture.yml",
    ROOT / ".github" / "workflows" / "vidhi-architecture.yml",
)
GUIDE = ROOT / "docs" / "setup-guide.md"


@pytest.mark.spec033_AC1
def test_there_is_no_reminder_job_or_command(monkeypatch: pytest.MonkeyPatch) -> None:
    assert "remind" not in WORKFLOW.read_text(encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["harness-architecture-review", "remind", "--pr", "3"])
    with pytest.raises(SystemExit) as stop:
        command.main()
    assert stop.value.code == 2


@pytest.mark.spec033_AC2
@pytest.mark.spec033_AC6
@pytest.mark.parametrize("caller", CALLERS, ids=["project", "vidhi-ai"])
def test_only_a_manual_start_or_a_comment_starts_the_workflow(caller: Path) -> None:
    text = caller.read_text(encoding="utf-8")
    triggers = text.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
    assert "workflow_dispatch:" in triggers
    assert "issue_comment:" in triggers
    assert "pull_request" not in triggers
    assert "pull_request_target" not in WORKFLOW.read_text(encoding="utf-8")


@pytest.mark.spec033_AC3
def test_the_guide_asks_for_the_policy_only_for_the_code_review() -> None:
    text = GUIDE.read_text(encoding="utf-8")
    policy = text.split("### A public repository", 1)[1].split("\n### ", 1)[0]
    assert "vidhi-review.yml" in policy
    assert "vidhi-architecture.yml" not in policy
    assert "reminded" not in text


@pytest.mark.spec033_AC4
def test_the_raise_job_is_still_there() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "  raise:" in text
    assert "harness-architecture-review raise" in text


@pytest.mark.spec033_AC5
def test_an_old_reminder_setting_is_ignored_and_named(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)
    name_default_image(tmp_path)
    settings = tmp_path / ".harness" / "project.toml"
    text = settings.read_text(encoding="utf-8")
    settings.write_text(text + "\n[architecture-review]\nremind_after = 4\n", encoding="utf-8")
    version = load_project(tmp_path).vidhi_version
    outcome = diagnose(tmp_path, generic_dir=ROOT / "rules", running_version=version)
    assert outcome.code == 0
    assert "remind_after is no longer used" in outcome.stdout


@pytest.mark.spec033_AC5
def test_a_wrong_old_reminder_value_does_not_break_the_settings(tmp_path: Path) -> None:
    write_settings(tmp_path, "\n[architecture-review]\nremind_after = 0\n")
    assert load_project(tmp_path).architecture_page == "docs/system/architecture.md"
