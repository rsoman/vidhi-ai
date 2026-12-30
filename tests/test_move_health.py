"""The health check harness-move runs after writing."""

import shutil
from pathlib import Path

import pytest

from tests.conftest import name_default_image
from vidhi.services import move

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.spec013_AC5
def test_the_running_version_is_checked_here(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)
    name_default_image(tmp_path)
    code, text = move.health_check(tmp_path, "0.2.0", running="0.2.0", rules_dir=ROOT / "rules")
    assert (code, text) == (0, "The health check passed.")


@pytest.mark.spec013_AC5
def test_another_version_is_checked_with_its_own_doctor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[list[str]] = []

    def fake(command: list[str], *, cwd: Path) -> tuple[int, str]:
        """Remember the command instead of running it."""
        ran.append(command)
        return 1, "one problem"

    monkeypatch.setattr(move, "run_captured", fake)
    result = move.health_check(tmp_path, "0.1.0", running="0.2.0", rules_dir=ROOT / "rules")
    assert result == (1, "one problem")
    source = "git+https://github.com/rsoman/vidhi-ai@v0.1.0"
    assert ran == [["uvx", "--from", source, "harness-doctor"]]
