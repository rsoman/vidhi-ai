"""Step definitions for features/floor.feature (spec 001 AC12, ADR 0001 section 3)."""

from pathlib import Path

from pytest_bdd import given, parsers, scenarios

from tests.conftest import EXAMPLE_SETTINGS
from vidhi.core.project import Project, load_project

scenarios("floor.feature")


@given(
    parsers.parse('project settings whose forbidden list is only "{entry}"'),
    target_fixture="project",
)
def minimal_forbidden(tmp_path: Path, entry: str) -> Project:
    start = EXAMPLE_SETTINGS.index("forbidden = [")
    end = EXAMPLE_SETTINGS.index("]", start) + 1
    settings = EXAMPLE_SETTINGS[:start] + f'forbidden = ["{entry}"]' + EXAMPLE_SETTINGS[end:]
    (tmp_path / ".harness").mkdir()
    (tmp_path / ".harness" / "project.toml").write_text(settings, encoding="utf-8")
    return load_project(tmp_path)
