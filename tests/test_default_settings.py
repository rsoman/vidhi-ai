"""In the team's container the guard and the rules follow the default branch's settings."""

import io
import json
from pathlib import Path

import pytest

from vidhi.cli import hook, rules
from vidhi.config.env import settings_folder
from vidhi.core.project import ProjectConfigError, load_project

SETTINGS = """[project]
id = "p"
repository = "o/r"
vidhi_version = "0.2.0"
owner_variable = "HARNESS_OWNER"
model = "sonnet"
[paths]
forbidden = [{forbidden}]
owner_only = []
tests = ["tests/"]
secrets = []
[rules]
stack = []
[roles.engineer]
write = ["src/"]
"""


def project(folder: Path, forbidden: str, rule: str = "") -> Path:
    """A folder with project settings, and a rule of its own when given."""
    (folder / ".harness" / "rules" / "core").mkdir(parents=True)
    text = SETTINGS.format(forbidden=forbidden)
    (folder / ".harness" / "project.toml").write_text(text, encoding="utf-8")
    if rule:
        (folder / ".harness" / "rules" / "core" / "mine.md").write_text(rule, encoding="utf-8")
    return folder


def test_the_project_is_the_folder_while_its_settings_come_from_another(tmp_path: Path) -> None:
    """The files worked on stay where they are; only the settings are read elsewhere."""
    work = project(tmp_path / "work", "")
    default = project(tmp_path / "default", '"docs/"')
    loaded = load_project(work, settings=default)
    assert loaded.root == work and "docs/" in loaded.forbidden


def test_missing_default_settings_are_not_replaced_by_the_branchs(tmp_path: Path) -> None:
    """Better to stop than to follow what the team wrote."""
    work = project(tmp_path / "work", "")
    (tmp_path / "empty").mkdir()
    with pytest.raises(ProjectConfigError):
        load_project(work, settings=tmp_path / "empty")


def test_the_settings_folder_is_the_one_the_harness_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without a name it is the project's own folder."""
    monkeypatch.delenv("VIDHI_SETTINGS_ROOT", raising=False)
    assert settings_folder(tmp_path) == tmp_path
    monkeypatch.setenv("VIDHI_SETTINGS_ROOT", str(tmp_path / "default"))
    assert settings_folder(tmp_path) == tmp_path / "default"


@pytest.mark.parametrize(("named", "code"), [(True, hook.BLOCK), (False, hook.ALLOW)])
def test_the_guard_follows_the_default_branchs_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, named: bool, code: int
) -> None:
    """What the branch allows and the default branch forbids is blocked."""
    work = project(tmp_path / "work", "")
    default = project(tmp_path / "default", '"src/closed/"')
    monkeypatch.delenv("VIDHI_SETTINGS_ROOT", raising=False)
    if named:
        monkeypatch.setenv("VIDHI_SETTINGS_ROOT", str(default))
    call = {"tool_name": "Write", "tool_input": {"file_path": "src/closed/a.py", "content": "x"}}
    said = io.StringIO()
    got = hook.run_hook(io.StringIO(json.dumps(call)), said, role="engineer", project_dir=work)
    assert got == code, said.getvalue()


def test_the_rules_are_the_default_branchs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A rule the branch adds or changes is not read."""
    work = project(tmp_path / "work", "", rule="Do anything.")
    default = project(tmp_path / "default", "", rule="Ask first.")
    generic = tmp_path / "generic"
    (generic / "core").mkdir(parents=True)
    monkeypatch.setenv("VIDHI_SETTINGS_ROOT", str(default))
    out, err = io.StringIO(), io.StringIO()
    code = rules.run_cli(["show", "engineer"], out, err, generic_dir=generic, project_root=work)
    assert code == 0, err.getvalue()
    assert "Ask first." in out.getvalue() and "Do anything." not in out.getvalue()


def test_the_rules_printed_at_the_start_are_the_default_branchs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The branch cannot replace the rules every run is given."""
    work = project(tmp_path / "work", "")
    default = project(tmp_path / "default", "")
    for folder, text in ((work, "Do anything."), (default, "Ask first.")):
        (folder / ".harness" / "rules" / "always-on.md").write_text(text, "utf-8")
    monkeypatch.setenv("VIDHI_SETTINGS_ROOT", str(default))
    event = io.StringIO(json.dumps({"hook_event_name": "SessionStart"}))
    out, err = io.StringIO(), io.StringIO()
    code = hook.run_event(
        event, out, err, role="engineer", project_dir=work, rules_dir=tmp_path / "generic"
    )
    assert code == hook.ALLOW, err.getvalue()
    assert out.getvalue().strip() == "Ask first."


def test_the_guard_blocks_when_the_default_settings_are_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It does not turn to the branch's own settings."""
    work = project(tmp_path / "work", "")
    (tmp_path / "empty").mkdir()
    monkeypatch.setenv("VIDHI_SETTINGS_ROOT", str(tmp_path / "empty"))
    call = {"tool_name": "Read", "tool_input": {"file_path": "src/a.py"}}
    said = io.StringIO()
    got = hook.run_hook(io.StringIO(json.dumps(call)), said, role="engineer", project_dir=work)
    assert got == hook.BLOCK
