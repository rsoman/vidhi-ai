"""Step definitions for features/project_data.feature (spec 002 AC35)."""

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from vidhi.core.markers import Marker, read_markers
from vidhi.core.project import Project, ProjectConfigError, load_project

scenarios("project_data.feature")


@pytest.fixture
def outcome() -> dict[str, object]:
    return {}


@given("a repository with the example project settings", target_fixture="root")
def repo_with_settings(example_repo: Path) -> Path:
    return example_repo


@given("a repository without project settings", target_fixture="root")
def repo_without_settings(tmp_path: Path) -> Path:
    return tmp_path


@when("the harness loads the project")
def loads(root: Path, outcome: dict[str, object]) -> None:
    try:
        outcome["project"] = load_project(root)
    except ProjectConfigError as error:
        outcome["error"] = str(error)


@then(parsers.parse('the project id is "{value}"'))
def project_id(outcome: dict[str, object], value: str) -> None:
    project = outcome["project"]
    assert isinstance(project, Project)
    assert project.id == value


@then(parsers.parse('the repository is "{value}"'))
def repository(outcome: dict[str, object], value: str) -> None:
    project = outcome["project"]
    assert isinstance(project, Project)
    assert project.repository == value


@then(parsers.parse('loading fails with a message mentioning "{text}"'))
def loading_fails(outcome: dict[str, object], text: str) -> None:
    assert text in str(outcome["error"])


@given(
    parsers.parse(
        'a comment with a review marker for project "{mine}" and one for project "{other}"'
    ),
    target_fixture="comment",
)
def two_project_comment(mine: str, other: str) -> str:
    return (
        f"Verdict: PASS\n<!-- harness-review v1 project={mine} blocking=2 nonblocking=1 -->\n"
        f"<!-- harness-review v1 project={other} blocking=5 nonblocking=0 -->"
    )


@given(parsers.parse('a comment "{text}"'), target_fixture="comment")
def a_comment(text: str) -> str:
    return text


@when(parsers.parse('the harness reads the review markers for project "{project}"'))
def read_review(comment: str, project: str, outcome: dict[str, object]) -> None:
    outcome["markers"] = read_markers(comment, kind="review", project=project)


@then(parsers.parse("it finds {count:d} marker"))
@then(parsers.parse("it finds {count:d} markers"))
def finds(outcome: dict[str, object], count: int) -> None:
    markers = outcome["markers"]
    assert isinstance(markers, list)
    assert len(markers) == count  # pyright: ignore[reportUnknownArgumentType]


@then(parsers.parse('the marker has blocking "{value}"'))
def marker_blocking(outcome: dict[str, object], value: str) -> None:
    markers = outcome["markers"]
    assert isinstance(markers, list)
    first = markers[0]  # pyright: ignore[reportUnknownVariableType]
    assert isinstance(first, Marker)
    assert first.fields["blocking"] == int(value)
