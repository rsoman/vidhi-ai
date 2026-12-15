"""Step definitions for features/test_guard.feature (spec 002 AC12)."""

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import git
from vidhi.core.project import load_project
from vidhi.services.test_guard import GuardResult, check_tests

scenarios("test_guard.feature")

FROZEN_TEST = "def test_one():\n    assert 1 == 1\n"


@pytest.fixture
def state() -> dict[str, object]:
    return {"allowed": False}


@given(parsers.parse('a repository with a frozen test file "{path}"'), target_fixture="repo")
def repo_with_frozen_test(git_repo: Path, path: str, state: dict[str, object]) -> Path:
    target = git_repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(FROZEN_TEST, encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "Red: example")
    state["freeze"] = git(git_repo, "rev-parse", "HEAD")
    return git_repo


@given("no freeze point was recorded")
def no_freeze(state: dict[str, object]) -> None:
    state["freeze"] = None


def _commit(repo: Path, message: str) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


@when(parsers.parse('the engineer replaces a line in "{path}"'))
def replace_line(repo: Path, path: str) -> None:
    (repo / path).write_text("def test_one():\n    assert True\n", encoding="utf-8")
    _commit(repo, "Implement AC1")


@when(parsers.parse('the engineer deletes "{path}"'))
def delete_file(repo: Path, path: str) -> None:
    (repo / path).unlink()
    _commit(repo, "Implement AC1")


@when(parsers.parse('the engineer changes "{path}"'))
def change_code(repo: Path, path: str) -> None:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("VALUE = 1\n", encoding="utf-8")
    _commit(repo, "Implement AC1")


@when(parsers.parse('the engineer adds "{path}"'))
def add_test(repo: Path, path: str) -> None:
    (repo / path).write_text("def test_new():\n    assert True\n", encoding="utf-8")
    _commit(repo, "Implement AC1")


@when(parsers.parse('the engineer appends a test to "{path}"'))
def append_test(repo: Path, path: str) -> None:
    with (repo / path).open("a", encoding="utf-8") as handle:
        handle.write("\n\ndef test_two():\n    assert 2 == 2\n")
    _commit(repo, "Implement AC1")


@when(parsers.parse('the engineer inserts a skip marker above the test in "{path}"'))
def insert_skip(repo: Path, path: str) -> None:
    (repo / path).write_text(
        "import pytest\n\n\n@pytest.mark.skip\n" + FROZEN_TEST, encoding="utf-8"
    )
    _commit(repo, "Implement AC1")


@when(parsers.parse('the engineer inserts an early return into the test in "{path}"'))
def insert_return(repo: Path, path: str) -> None:
    (repo / path).write_text("def test_one():\n    return\n    assert 1 == 1\n", encoding="utf-8")
    _commit(repo, "Implement AC1")


@when("the owner allowed test changes")
def owner_allowed(state: dict[str, object]) -> None:
    state["allowed"] = True


@pytest.fixture
def result(repo: Path, state: dict[str, object]) -> GuardResult:
    freeze = state["freeze"]
    assert freeze is None or isinstance(freeze, str)
    return check_tests(
        repo, load_project(repo), freeze=freeze, head="HEAD", allowed=bool(state["allowed"])
    )


@then("the test guard fails")
def guard_fails(result: GuardResult) -> None:
    assert not result.passed


@then("the test guard passes")
def guard_passes(result: GuardResult) -> None:
    assert result.passed, result.message


@then(parsers.parse('the guard message mentions "{text}"'))
def guard_message(result: GuardResult, text: str) -> None:
    assert text in result.message
