"""The red check and the fix proof run tests with no keys and a time limit."""

import json
import sys
import time
from pathlib import Path

import pytest

from tests.conftest import git
from vidhi.core.project import load_project
from vidhi.core.test_runs import FileRun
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
    """The proof of a fix passes no GitHub token on."""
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
    """The check of new tests passes no GitHub token on."""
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
    """A check out of time passes neither a new test nor a fix."""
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


# Writes down which sign-ins each run was handed, then fails until value.txt says 2.
RECORDING = """import os
from pathlib import Path

NAMES = ("GH_TOKEN", "VIDHI_AGENT_TOKEN", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")


def test_it():
    with open({seen!r}, "a") as file:
        file.write(",".join(n for n in NAMES if n in os.environ) + ";")
    assert Path(__file__).parents[1].joinpath("value.txt").read_text().strip() == "2"
"""


@pytest.mark.spec063_AC1
@pytest.mark.spec063_AC12
def test_neither_run_of_a_fix_proof_is_handed_a_sign_in(
    git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run before the fix and the run after it get no sign-in."""
    _repo_with_bug(git_repo)
    seen = tmp_path / "seen.txt"
    (git_repo / "tests").mkdir(exist_ok=True)
    test = RECORDING.replace("{seen!r}", repr(str(seen)))
    (git_repo / "tests" / "test_value.py").write_text(test, encoding="utf-8")
    (git_repo / "value.txt").write_text("2\n", encoding="utf-8")
    fix = _commit(git_repo, "fix")
    for name in ("GH_TOKEN", "VIDHI_AGENT_TOKEN", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"):
        monkeypatch.setenv(name, "made-up")

    result = check_regression(
        git_repo, load_project(git_repo), fix_sha=fix, test_path="tests/test_value.py"
    )

    assert result.passed, result.message
    assert seen.read_text(encoding="utf-8") == ";;"


STOP = "The test run was stopped after 10 minutes."


@pytest.mark.spec063_AC9
@pytest.mark.parametrize("stopped_run", [1, 2], ids=["before the fix", "after the fix"])
def test_a_fix_proof_with_either_run_stopped_proves_nothing(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, stopped_run: int
) -> None:
    """A stopped run, before or after the fix, is not proof."""
    _repo_with_bug(git_repo)
    (git_repo / "tests").mkdir(exist_ok=True)
    (git_repo / "tests" / "test_value.py").write_text(TEST, encoding="utf-8")
    (git_repo / "value.txt").write_text("2\n", encoding="utf-8")
    fix = _commit(git_repo, "fix")
    calls: list[int] = []

    def run_file(*args: object, **kwargs: object) -> FileRun:
        """The runs a sound fix would give, except that one of them is stopped."""
        calls.append(1)
        if len(calls) == stopped_run:
            return FileRun(False, problem=STOP, stopped=True)
        fixed = len(calls) == 2
        inner = "" if fixed else '<failure message="assert 1 == 2"/>'
        return FileRun(fixed, f'<testsuite><testcase name="t">{inner}</testcase></testsuite>')

    monkeypatch.setattr("vidhi.services.test_runner.run_file", run_file)

    result = check_regression(
        git_repo, load_project(git_repo), fix_sha=fix, test_path="tests/test_value.py"
    )

    assert not result.passed
    assert result.message == STOP


@pytest.mark.spec063_AC9
def test_a_stopped_run_of_the_earlier_tests_is_reported(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the run of the older tests is stopped, the step says so."""
    _repo_with_bug(git_repo)
    (git_repo / "tests").mkdir(exist_ok=True)
    test = git_repo / "tests" / "test_value.py"
    test.write_text("def test_old():\n    assert True\n", encoding="utf-8")
    base = _commit(git_repo, "old test")
    test.write_text(test.read_text() + "\n\ndef test_new():\n    assert 0\n", encoding="utf-8")
    _commit(git_repo, "new test")

    def run_file(checkout: Path, *args: object, **kwargs: object) -> FileRun:
        """Stops the run in the copy of the base commit."""
        if checkout.name == "base":
            return FileRun(False, problem=STOP, stopped=True)
        return FileRun(False, "<testsuite/>")

    monkeypatch.setattr("vidhi.services.test_runner.run_file", run_file)

    result = red_check(git_repo, load_project(git_repo), base=base)

    assert result.problems == (f"tests/test_value.py: {STOP}",)


@pytest.mark.spec063_AC9
def test_all_the_files_of_a_change_share_one_time_limit(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The check of new tests gives its second file less time than its first."""
    base = _repo_with_bug(git_repo)
    (git_repo / "tests").mkdir(exist_ok=True)
    for name in ("test_one.py", "test_two.py"):
        (git_repo / "tests" / name).write_text("def test_it():\n    assert 0\n", encoding="utf-8")
    _commit(git_repo, "two tests")
    given: list[int] = []

    def run_file(*args: object, seconds: int, **kwargs: object) -> FileRun:
        """Takes a while and notes how much time it was given."""
        given.append(seconds)
        time.sleep(1.1)
        return FileRun(False, "<testsuite/>")

    monkeypatch.setattr("vidhi.services.test_runner.run_file", run_file)
    monkeypatch.setattr("vidhi.services.test_runner.CHECK_SECONDS", 100)

    red_check(git_repo, load_project(git_repo), base=base)

    assert given[1] < given[0]
