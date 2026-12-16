"""The [design] system setting: where a project's design system lives (spec 009 AC5, AC7).

Each test writes the example project settings with an optional [design] table into a temp folder
and loads them, as harness-step does.
"""

from pathlib import Path

import pytest

from tests.conftest import write_settings
from vidhi.core.guard import decide
from vidhi.core.project import Project, ProjectConfigError, load_project


def _project(root: Path, design: str | None = None, roles: str = "") -> Project:
    """The example project, with a [design] table holding the given lines when design is given."""
    extra = "" if design is None else f"\n[design]\n{design}\n"
    write_settings(root, roles + extra)
    return load_project(root)


@pytest.mark.spec009_AC5
def test_the_design_system_paths_are_loaded(tmp_path: Path) -> None:
    project = _project(tmp_path, 'system = ["docs/design/", "docs/visual-language.md"]')
    assert project.design_system == ("docs/design/", "docs/visual-language.md")


@pytest.mark.spec009_AC7
def test_a_project_with_no_design_table_has_no_design_system(tmp_path: Path) -> None:
    assert _project(tmp_path).design_system == ()


@pytest.mark.spec009_AC7
def test_an_empty_list_means_no_design_system(tmp_path: Path) -> None:
    assert _project(tmp_path, "system = []").design_system == ()


@pytest.mark.spec009_AC5
@pytest.mark.parametrize(
    "value",
    ['"docs/design/"', "[1]", '["../outside"]', '["docs/../../x"]', '["/etc/design"]', '[""]'],
)
def test_a_bad_design_system_setting_is_refused_naming_the_setting(
    tmp_path: Path, value: str
) -> None:
    with pytest.raises(ProjectConfigError, match=r"\[design\] system"):
        _project(tmp_path, f"system = {value}")


@pytest.mark.spec009_AC5
def test_a_drive_path_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ProjectConfigError, match=r"\[design\] system"):
        _project(tmp_path, 'system = ["C:/design"]')


@pytest.mark.spec009_AC6
def test_the_designer_may_write_the_design_system_and_nothing_else(tmp_path: Path) -> None:
    project = _project(tmp_path, 'system = ["docs/design/"]')
    assert decide(
        "designer", "Write", {"file_path": str(tmp_path / "docs/design/tokens.md")}, project
    ).allowed
    assert not decide(
        "designer", "Write", {"file_path": str(tmp_path / "src/app.py")}, project
    ).allowed


@pytest.mark.spec009_AC6
def test_the_design_paths_are_added_to_a_designer_area_the_project_already_has(
    tmp_path: Path,
) -> None:
    roles = '\n[roles.designer]\nwrite = ["docs/screens/"]\n'
    project = _project(tmp_path, 'system = ["docs/design/"]', roles)
    assert project.role_writes["designer"] == ("docs/screens/", "docs/design/")


@pytest.mark.spec009_AC6
def test_other_roles_do_not_get_the_design_paths(tmp_path: Path) -> None:
    project = _project(tmp_path, 'system = ["docs/design/"]')
    assert not decide(
        "engineer", "Write", {"file_path": str(tmp_path / "docs/design/tokens.md")}, project
    ).allowed


@pytest.mark.spec009_AC7
def test_without_a_design_system_the_designer_gets_no_new_area(tmp_path: Path) -> None:
    assert "designer" not in _project(tmp_path).role_writes
