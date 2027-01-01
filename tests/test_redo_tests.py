"""Building cannot change the plan or spec, and a revised plan's tests are redone (spec 083)."""

import json
import os
from pathlib import Path

import pytest

from tests.conftest import git
from tests.plan_fakes import APPROVED, CHALLENGED, PLAN, PLANNED, SPEC, context, plan_pr
from tests.test_red_output import RUNNER
from vidhi.core.project import Project, load_project
from vidhi.core.replan import Redo
from vidhi.core.test_dispute import RAISING_STEPS
from vidhi.services import plan_lock
from vidhi.services.red_check import red_check
from vidhi.services.run_step import ClaudeRun, run_step

REFUSED = "The push is refused: building cannot change the spec or the approved plan."
PASSING = 'def test_kept():\n    """Test."""\n    assert True\n'
NEW_WAY = PASSING + '\n\ndef test_new():\n    """Test."""\n    assert 1 == 2\n'


def _commit(repo: Path, path: str, text: str | None) -> str:
    """Commit one file, or its removal, and give the commit's id."""
    if text is None:
        (repo / path).unlink()
    else:
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", path)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(git_repo: Path) -> Path:
    """The example project with a pytest runner, a plan, a spec and two built tests."""
    settings = git_repo / ".harness" / "project.toml"
    text = settings.read_text(encoding="utf-8").replace('tests = ["', 'tests = ["tests/", "')
    settings.write_text(text + RUNNER, encoding="utf-8")
    git(git_repo, "config", "user.email", "test@example.invalid")
    git(git_repo, "config", "user.name", "Test")
    _commit(git_repo, PLAN, "the plan\n")
    _commit(git_repo, SPEC, "the spec\n")
    _commit(git_repo, "tests/test_a.py", PASSING)
    _commit(git_repo, "tests/test_b.py", PASSING)
    return git_repo


def _lock(monkeypatch: pytest.MonkeyPatch, repo: Path) -> None:
    """Lock the plan and spec at this commit, as harness-step does while building."""
    monkeypatch.setenv("VIDHI_APPROVED_PLAN", git(repo, "rev-parse", "HEAD"))
    monkeypatch.setenv("VIDHI_LOCKED_SPECS", "1")


@pytest.mark.spec083_AC3
@pytest.mark.parametrize("path", [PLAN, SPEC])
def test_building_may_not_change_the_plan_or_spec(
    repo: Path, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    _lock(monkeypatch, repo)
    _commit(repo, path, "changed\n")
    assert REFUSED in plan_lock.refusal(repo, dict(os.environ))


@pytest.mark.spec083_AC3
def test_building_may_change_code_and_product_pages(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _lock(monkeypatch, repo)
    _commit(repo, "docs/product/build.md", "more\n")
    assert plan_lock.refusal(repo, dict(os.environ)) == ""


@pytest.mark.spec083_AC3
@pytest.mark.parametrize("name", ["implement", "fix", "triage"])
def test_build_steps_are_given_the_lock(example_repo: Path, name: str) -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED)
    seen: dict[str, str] = {}

    def claude(command: list[str], env: dict[str, str]) -> str:
        seen.update(env)
        return ""

    run_step(name, 7, context(load_project(example_repo), github), ClaudeRun(claude))
    assert (seen["VIDHI_APPROVED_PLAN"], seen["VIDHI_LOCKED_SPECS"]) == ("c1", "1")


def _redo(monkeypatch: pytest.MonkeyPatch, repo: Path, *allowed: str) -> str:
    """Say the tests are being redone from this commit, with these files allowed to change."""
    freeze = git(repo, "rev-parse", "HEAD")
    data = {"freeze": freeze, "base": freeze, "allowed": list(allowed)}
    monkeypatch.setenv("VIDHI_REDO", json.dumps(data))
    return freeze


@pytest.mark.spec083_AC5
def test_only_listed_tests_may_change_during_a_redo(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _redo(monkeypatch, repo, "tests/test_a.py")
    _commit(repo, "tests/test_a.py", NEW_WAY.replace("True", "False"))
    assert plan_lock.refusal(repo, dict(os.environ)) == ""
    _commit(repo, "tests/test_b.py", "x = 1\n")
    said = plan_lock.refusal(repo, dict(os.environ))
    assert "tests/test_b.py" in said and "test_a" not in said


@pytest.mark.spec083_AC5
def test_a_changed_test_file_needs_one_failing_test(repo: Path) -> None:
    freeze = git(repo, "rev-parse", "HEAD")
    project: Project = load_project(repo)
    redo = Redo(freeze, {"tests/test_a.py": "change", "tests/test_b.py": "remove"})
    _commit(repo, "tests/test_b.py", None)
    _commit(repo, "tests/test_a.py", PASSING + "# changed\n")
    assert not red_check(repo, project, base=freeze, redo=redo).passed
    _commit(repo, "tests/test_a.py", NEW_WAY)
    assert red_check(repo, project, base=freeze, redo=redo).passed


@pytest.mark.spec083_AC5
def test_a_redo_that_only_removes_tests_passes(repo: Path) -> None:
    freeze = git(repo, "rev-parse", "HEAD")
    _commit(repo, "tests/test_b.py", None)
    redo = Redo(freeze, {"tests/test_b.py": "remove"})
    assert red_check(repo, load_project(repo), base=freeze, redo=redo).passed


@pytest.mark.spec083_AC7
def test_the_tests_step_may_dispute_a_test() -> None:
    assert "tests" in RAISING_STEPS
