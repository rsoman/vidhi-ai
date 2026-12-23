"""Setup goes on to the GitHub settings when the owner says no to the proposed files."""

from pathlib import Path

import pytest

from tests.ghfake import FakeGh
from tests.test_setup_command import NOW, Script, repo
from tests.test_setup_command import _run as run_setup
from tests.test_setup_command import _snapshot as snapshot

__all__ = ["repo"]

NO_FILES = {**NOW, "Write these files": "n", "Apply": "y"}
WARNING = "test-guard / test-guard"


def _with_settings(root: Path) -> None:
    """Set the project up, so that it has a settings file and works already."""
    run_setup(root, Script({"Write these files": "y", "GitHub settings": "manual"}))


@pytest.mark.spec058_AC1
def test_no_to_the_files_writes_nothing_and_goes_on_to_github(repo: Path) -> None:
    _with_settings(repo)
    (repo / ".github" / "ISSUE_TEMPLATE" / "bug.yml").unlink()
    before = snapshot(repo)
    gh = FakeGh()
    code, out = run_setup(repo, Script(NO_FILES), gh=gh)
    assert code == 0, out
    assert snapshot(repo) == before
    assert gh.variables == {"HARNESS_OWNER": "acme", "VIDHI_AGENT_SLUG": "acme-team"}
    assert "Health check" not in out


@pytest.mark.spec058_AC2
def test_without_a_settings_file_setup_ends_and_says_why(repo: Path) -> None:
    before = snapshot(repo)
    script = Script(NO_FILES)
    code, out = run_setup(repo, script)
    assert code == 0, out
    assert "Stopped: the GitHub settings need .harness/project.toml." in out
    assert "Run setup again and say yes to the files." in out
    assert snapshot(repo) == before
    assert not any("GitHub settings" in prompt for prompt in script.prompts)


@pytest.mark.spec058_AC3
def test_the_end_says_what_was_left_out(repo: Path) -> None:
    _with_settings(repo)
    (repo / ".github" / "ISSUE_TEMPLATE" / "bug.yml").unlink()
    code, out = run_setup(repo, Script(NO_FILES))
    assert code == 0, out
    assert out.rstrip().endswith("Files: left out. Run setup again to get them.")


@pytest.mark.spec058_AC3
def test_nothing_is_said_as_left_out_when_the_files_were_written(repo: Path) -> None:
    _, out = run_setup(repo, Script({"Write these files": "y", "GitHub settings": "manual"}))
    assert "left out" not in out


@pytest.mark.spec058_AC1
def test_a_check_no_workflow_reports_is_warned_about(repo: Path) -> None:
    _with_settings(repo)
    (repo / ".github" / "workflows" / "vidhi-test-guard.yml").unlink()
    code, out = run_setup(repo, Script(NO_FILES))
    assert code == 0, out
    assert WARNING in out.split("Apply: ")[0]


@pytest.mark.spec058_AC1
def test_no_warning_when_the_workflow_is_there(repo: Path) -> None:
    _with_settings(repo)
    (repo / ".github" / "ISSUE_TEMPLATE" / "bug.yml").unlink()
    _, out = run_setup(repo, Script(NO_FILES))
    assert "blocks every pull request" not in out


@pytest.mark.spec058_AC2
@pytest.mark.parametrize(
    "broken", [b"[project\n[oops", b"", b"# caf\xe9\n"], ids=["not TOML", "empty", "not UTF-8"]
)
def test_an_unreadable_settings_file_stops_before_github(repo: Path, broken: bytes) -> None:
    _with_settings(repo)
    (repo / ".github" / "ISSUE_TEMPLATE" / "bug.yml").unlink()
    (repo / ".harness" / "project.toml").write_bytes(broken)
    script = Script(NO_FILES)
    gh = FakeGh()
    code, out = run_setup(repo, script, gh=gh)
    assert code == 1, out
    assert "Stopped: the GitHub settings need a readable .harness/project.toml" in out
    assert gh.variables == {}
    assert not any("GitHub settings" in prompt for prompt in script.prompts)
