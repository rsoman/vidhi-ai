"""harness-rules show <role> (spec 001 AC8, ADR 0001 section 4)."""

from io import StringIO
from pathlib import Path

import pytest

from tests.conftest import write_settings
from vidhi.cli.rules import run_cli
from vidhi.config.env import generic_dir


def _setup(tmp_path: Path) -> tuple[Path, Path]:
    generic = tmp_path / "rules"
    (generic / "core").mkdir(parents=True)
    (generic / "core" / "writing.md").write_text("No em dashes.\n", encoding="utf-8")
    project = tmp_path / "project"
    write_settings(project)
    return generic, project


def test_show_prints_resolved_rules_and_hash(tmp_path: Path) -> None:
    generic, project = _setup(tmp_path)
    out, err = StringIO(), StringIO()
    code = run_cli(["show", "engineer"], out, err, generic_dir=generic, project_root=project)
    assert code == 0, err.getvalue()
    assert "## core/writing.md (generic)" in out.getvalue()
    assert "rules-hash: " in out.getvalue()


def test_missing_generic_folder_fails_clearly(tmp_path: Path) -> None:
    _, project = _setup(tmp_path)
    out, err = StringIO(), StringIO()
    code = run_cli(["show", "engineer"], out, err, generic_dir=None, project_root=project)
    assert code == 1
    assert "CLAUDE_PLUGIN_ROOT" in err.getvalue()


def test_usage_error(tmp_path: Path) -> None:
    generic, project = _setup(tmp_path)
    out, err = StringIO(), StringIO()
    assert run_cli([], out, err, generic_dir=generic, project_root=project) == 2
    assert "usage: harness-rules show <role>" in err.getvalue()


def test_unknown_role_fails(tmp_path: Path) -> None:
    generic, project = _setup(tmp_path)
    out, err = StringIO(), StringIO()
    code = run_cli(["show", "enginer"], out, err, generic_dir=generic, project_root=project)
    assert code == 1
    assert "enginer" in err.getvalue()


def test_stack_from_project_settings_selects_stack_rules(tmp_path: Path) -> None:
    """[rules] stack in .harness/project.toml decides which stack rules load (spec 001 AC6)."""
    generic, project = _setup(tmp_path)
    (generic / "stack").mkdir()
    (generic / "stack" / "react.md").write_text("React rules.\n", encoding="utf-8")
    (generic / "stack" / "angular.md").write_text("Angular rules.\n", encoding="utf-8")
    settings = project / ".harness" / "project.toml"
    settings.write_text(
        settings.read_text(encoding="utf-8") + '\n[rules]\nstack = ["react"]\n', encoding="utf-8"
    )
    out, err = StringIO(), StringIO()
    code = run_cli(["show", "engineer"], out, err, generic_dir=generic, project_root=project)
    assert code == 0, err.getvalue()
    assert "## stack/react.md (generic)" in out.getvalue()
    assert "angular" not in out.getvalue()


def test_a_step_loads_its_rules_only_inside_its_own_role(tmp_path: Path) -> None:
    """Spec 001 AC29: each step skill's first command is `harness-rules show <role> --step`, so
    the skill refuses when harness-step did not start it, even if the plugin hook did not fire."""
    generic, project = _setup(tmp_path)
    out, err = StringIO(), StringIO()
    args = ["show", "engineer", "--step"]
    assert run_cli(args, out, err, generic_dir=generic, project_root=project, role="engineer") == 0
    assert "## core/writing.md" in out.getvalue()
    for wrong in (None, "qa"):
        out, err = StringIO(), StringIO()
        assert run_cli(args, out, err, generic_dir=generic, project_root=project, role=wrong) == 1
        assert out.getvalue() == ""
        assert "Start this step with harness-step" in err.getvalue()


def test_the_owner_shows_any_roles_rules_without_a_role(tmp_path: Path) -> None:
    """Spec 001 AC8: without --step, the owner's own session can list a role's rules."""
    generic, project = _setup(tmp_path)
    out, err = StringIO(), StringIO()
    assert run_cli(["show", "qa"], out, err, generic_dir=generic, project_root=project) == 0


def test_the_rules_are_found_without_any_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    """In a Bash call inside a skill, CLAUDE_PLUGIN_ROOT may be unset: the rules that ship with
    the package are used then (bundled in the wheel, or the repository's rules/ in development)."""
    monkeypatch.delenv("VIDHI_RULES_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    found = generic_dir()
    assert found is not None
    assert (found / "always-on.md").is_file()
