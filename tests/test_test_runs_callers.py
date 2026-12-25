"""The red check and the fix proof run tests with no keys and a time limit (spec 063)."""

import json
import sys
from pathlib import Path

import pytest

from tests.conftest import git
from vidhi.core.project import load_project
from vidhi.services.fix_loop import check_regression
from vidhi.services.red_check import red_check

RUNNER = f"""
[[runners]]
prefix = "tests/"
cwd = "."
command = [{json.dumps(sys.executable)}, "-m", "pytest", "-q", "-p", "no:cacheprovider", "{{path}}"]
junit = ["--junitxml", "{{junit}}"]
"""
# Fails as expected only when no token reached it, and passes once value.py says 2.
TEST = """import os
from pathlib import Path


def test_it():
    assert not [n for n in ("GH_TOKEN", "VIDHI_AGENT_TOKEN") if n in os.environ], "LEA" + "KED"
    assert Path(__file__).parents[1].joinpath("value.txt").read_text().strip() == "2"
"""


def _commit(repo: Path, message: str) -> str:
    """Commit everything and give the commit's id."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def _repo_with_bug(repo: Path) -> str:
    """A repository with a pytest kind of test and a wrong value. Returns that commit."""
    settings = repo / ".harness" / "project.toml"
    settings.write_text(settings.read_text(encoding="utf-8") + RUNNER, encoding="utf-8")
    (repo / "value.txt").write_text("1\n", encoding="utf-8")
    return _commit(repo, "base")


@pytest.mark.spec063_AC1
def test_the_fix_proof_hands_no_token_to_the_test(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _repo_with_bug(git_repo)
    (git_repo / "tests").mkdir(exist_ok=True)
    (git_repo / "tests" / "test_value.py").write_text(TEST, encoding="utf-8")
    (git_repo / "value.txt").write_text("2\n", encoding="utf-8")
    fix = _commit(git_repo, "fix")
    monkeypatch.setenv("GH_TOKEN", "made-up")
    monkeypatch.setenv("VIDHI_AGENT_TOKEN", "made-up")

    result = check_regression(
        git_repo, load_project(git_repo), fix_sha=fix, test_path="tests/test_value.py"
    )

    assert result.passed, result.message


@pytest.mark.spec063_AC1
def test_the_red_check_hands_no_token_to_the_test(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _repo_with_bug(git_repo)
    (git_repo / "tests").mkdir(exist_ok=True)
    (git_repo / "tests" / "test_value.py").write_text(TEST, encoding="utf-8")
    _commit(git_repo, "test")
    monkeypatch.setenv("GH_TOKEN", "made-up")
    monkeypatch.setenv("VIDHI_AGENT_TOKEN", "made-up")

    result = red_check(git_repo, load_project(git_repo), base=base)

    assert result.passed, result.problems
    assert "LEAKED" not in result.failures[0][1]


@pytest.mark.spec063_AC9
def test_a_stopped_run_is_neither_red_nor_proof(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _repo_with_bug(git_repo)
    (git_repo / "tests").mkdir(exist_ok=True)
    (git_repo / "tests" / "test_value.py").write_text(TEST, encoding="utf-8")
    fix = _commit(git_repo, "test")
    monkeypatch.setattr("vidhi.services.test_runner.CHECK_SECONDS", 0)
    project = load_project(git_repo)

    red = red_check(git_repo, project, base=base)
    proof = check_regression(git_repo, project, fix_sha=fix, test_path="tests/test_value.py")

    stopped = "The test run was stopped after 0 seconds in all."
    assert red.problems == (f"tests/test_value.py: {stopped}",)
    assert not proof.passed
    assert proof.message == stopped
