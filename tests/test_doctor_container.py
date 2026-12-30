"""The health check names what a project is missing for the team's container."""

import shutil
from pathlib import Path

import pytest

from vidhi.services.box_step import CLASH
from vidhi.services.doctor import check_project, diagnose
from vidhi.services.images import IMAGE_NOTE

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules"
IMAGE = "python:3.13@sha256:" + "f" * 64


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A project made from the template, with its GitHub workflows."""
    shutil.copytree(ROOT / "project-template", tmp_path, dirs_exist_ok=True)
    return tmp_path


def change(root: Path, *, image: str = "", more: str = "") -> None:
    """Give the project a default image, and more settings at the end."""
    path = root / ".harness" / "project.toml"
    text = path.read_text(encoding="utf-8")
    if image:
        text = text.replace("[tests]\n", f'[tests]\nimage = "{image}"\n')
    path.write_text(text + more, encoding="utf-8")


def kind(prefix: str, value: str, image: str = IMAGE) -> str:
    """One kind of test with its own image and one fixed value."""
    return (
        f'\n[[runners]]\nprefix = "{prefix}"\ncwd = "."\nimage = "{image}"\n'
        f'command = ["true", "{{path}}"]\nenv = {{ DB_NAME = "{value}" }}\n'
    )


def check(root: Path) -> list[str]:
    """The problems the health check finds."""
    return check_project(root, generic_dir=RULES, running_version="0.2.0")


def said(root: Path) -> tuple[int, list[str]]:
    """The health check's exit code and printed lines."""
    outcome = diagnose(root, generic_dir=RULES, running_version="0.2.0")
    return outcome.code, [line.text for line in outcome.lines]


def site_notes(lines: list[str]) -> list[str]:
    """The notes about the list of websites."""
    return [line for line in lines if line.startswith("Note:") and "[network] allowed" in line]


def test_a_project_with_no_list_of_websites_is_told_without_failing(project: Path) -> None:
    """No list is a valid choice, so it is a note."""
    change(project, image=IMAGE)

    code, lines = said(project)

    assert code == 0, lines
    assert len(site_notes(lines)) == 1


def test_a_project_with_a_list_gets_no_note(project: Path) -> None:
    """Nothing is said when the list is there."""
    change(project, image=IMAGE, more='\n[network]\nallowed = ["pypi.org"]\n')

    assert site_notes(said(project)[1]) == []


def test_a_project_with_no_default_image_is_named(project: Path) -> None:
    """Every kind of test has its own image, but the team's commands still need the default."""
    change(project, more=kind("tests/", "a"))

    problems = check(project)

    assert len(problems) == 1
    assert "no default image" in problems[0] and "[tests] image" in problems[0]


def test_one_name_with_two_values_across_kinds_is_named(project: Path) -> None:
    """A step would stop on it, so the health check says it first, in the same words."""
    change(project, image=IMAGE, more=kind("tests/", "a") + kind("web/", "b"))

    assert check(project) == [CLASH.format(name="DB_NAME")]


def test_one_name_with_one_value_passes(project: Path) -> None:
    """The same value everywhere is fine."""
    change(project, image=IMAGE, more=kind("tests/", "a") + kind("web/", "a"))

    assert check(project) == []


def test_a_project_with_no_workflows_of_the_harness_needs_none_of_this(project: Path) -> None:
    """Its steps run on the owner's computer, with no container."""
    shutil.rmtree(project / ".github" / "workflows")
    change(project, more=kind("tests/", "a") + kind("web/", "b"))

    _, lines = said(project)

    assert site_notes(lines) == []
    assert not any("DB_NAME" in line or "default image" in line for line in lines)


def test_a_project_whose_workflows_are_not_the_harnesss_needs_none_of_this(project: Path) -> None:
    """A workflow that only builds the project starts no team step."""
    folder = project / ".github" / "workflows"
    shutil.rmtree(folder)
    folder.mkdir()
    (folder / "build.yml").write_text("on: push\njobs: {}\n", encoding="utf-8")
    change(project, more=kind("tests/", "a") + kind("web/", "b"))

    _, lines = said(project)

    assert site_notes(lines) == []
    assert not any("DB_NAME" in line or "default image" in line for line in lines)


def test_two_places_for_a_report_are_not_a_clash(project: Path) -> None:
    """The harness fills each report's place itself and gives neither to the team."""
    change(project, image=IMAGE, more=kind("tests/", "a/{junit}") + kind("web/", "b/{junit}"))

    assert check(project) == []


def test_an_empty_list_of_websites_is_still_told(project: Path) -> None:
    """An empty list reaches nothing, the same as no list."""
    change(project, image=IMAGE, more="\n[network]\nallowed = []\n")

    code, lines = said(project)

    assert code == 0, lines
    assert len(site_notes(lines)) == 1


def test_a_project_with_no_kinds_of_test_and_no_default_image_is_named(project: Path) -> None:
    """Every step on GitHub needs the default image, also with nothing to test yet."""
    problems = check(project)

    assert len(problems) == 1
    assert "no default image" in problems[0]


@pytest.mark.parametrize(("image", "notes"), [("node:24@sha256:" + "f" * 64, 1), (IMAGE, 0)])
def test_a_kind_of_test_in_another_image_is_noted_without_failing(
    project: Path, image: str, notes: int
) -> None:
    """The team's commands run in the default image only."""
    change(project, image=IMAGE, more=kind("web/", "a", image))

    code, lines = said(project)

    assert code == 0, lines
    assert lines.count(IMAGE_NOTE) == notes
