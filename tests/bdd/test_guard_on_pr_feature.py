"""Step definitions for features/guard_on_pr.feature (spec 002 AC12, AC24)."""

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub
from vidhi.core.context import PrContext
from vidhi.core.project import load_project
from vidhi.services.test_guard import GuardResult, check_pr

scenarios("guard_on_pr.feature")

OWNER = "the-owner"


@pytest.fixture
def state() -> dict[str, str]:
    return {}


def _commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@given(
    parsers.parse('an AI-built PR {pr:d} in a repository with a frozen test "{path}"'),
    target_fixture="repo",
)
def ai_pr(git_repo: Path, path: str, state: dict[str, str]) -> Path:
    (git_repo / "README.md").write_text("example\n", encoding="utf-8")
    state["base"] = _commit(git_repo, "Initial")
    target = git_repo / path
    target.parent.mkdir(parents=True)
    target.write_text("def test_one():\n    assert 1 == 1\n", encoding="utf-8")
    state["freeze"] = _commit(git_repo, "Red: example")
    return git_repo


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


def _record(freeze: str) -> str:
    return (
        "<!-- harness-run v1 project=example role=lead-engineer step=review-tests round=1 "
        f"harness=h1 head={freeze} turns=3 duration_s=10 in=1 out=1 cache_read=0 "
        f"cache_write=0 est_usd=0.0010 outcome=ok freeze={freeze} -->"
    )


@given("the bot posted a test review run record with the freeze point")
def bot_record(github: FakeGitHub, state: dict[str, str]) -> None:
    github.post_as(BOT, _record(state["freeze"]))


@given(parsers.parse('"{author}" posted a test review run record with the freeze point'))
def other_record(github: FakeGitHub, state: dict[str, str], author: str) -> None:
    github.post_as(author, _record(state["freeze"]))


@given(parsers.parse('the engineer replaced a line in "{path}"'))
def replaced(repo: Path, github: FakeGitHub, path: str) -> None:
    (repo / path).write_text("def test_one():\n    assert True\n", encoding="utf-8")
    github.head_sha = _commit(repo, "Implement AC1")


@given(parsers.parse('the engineer changed "{path}" in an "{message}" commit'))
def changed_code(repo: Path, github: FakeGitHub, path: str, message: str) -> None:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("VALUE = 1\n", encoding="utf-8")
    github.head_sha = _commit(repo, message)


@given(parsers.parse('"{author}" commented "{text}"'))
def commented(github: FakeGitHub, author: str, text: str) -> None:
    github.post_as(author, text)


@given(parsers.parse('PR {pr:d} is labelled "{label}" instead'))
def relabel(github: FakeGitHub, label: str) -> None:
    github.labels = [label]


@when(parsers.parse("the test guard checks PR {pr:d}"), target_fixture="result")
def guard_checks(repo: Path, github: FakeGitHub, state: dict[str, str], pr: int) -> GuardResult:
    return check_pr(
        repo,
        PrContext(load_project(repo), github, frozenset({OWNER}), frozenset({BOT, OWNER})),
        pr=pr,
        base=state["base"],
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
