"""Step definitions for features/red_check.feature (spec 002 AC10). Runs real pytest.

Ported from Vaikhari's test_red_check_feature.py. Each scenario builds a git repository with the
example settings plus a pytest runner, commits a base, then commits the PR's tests on top.
vidhi.services.red_check is looked up when a step runs, so a missing module fails each scenario on
its own.
"""

import importlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub, approve_plan
from vidhi.core.context import PrContext
from vidhi.core.project import load_project
from vidhi.services.run_step import ClaudeRun, run_step

scenarios("red_check.feature")

TRUSTED = frozenset({BOT, "the-owner"})
# The interpreter running these tests has pytest; its absolute path needs no PATH lookup.
RUNNER = f"""
[[runners]]
prefix = "tests/"
cwd = "."
command = [{json.dumps(sys.executable)}, "-m", "pytest", "-q", "-p", "no:cacheprovider", "{{path}}"]
junit = ["--junitxml", "{{junit}}"]
"""
BODIES = {
    "fails an assertion": 'def test_it():\n    """Test."""\n    assert 1 == 2\n',
    "hits a stub that raises NotImplementedError": (
        "def stub():\n    raise NotImplementedError\n\n\ndef test_it():\n    stub()\n"
    ),
    "already passes": "def test_it():\n    assert True\n",
    "fails on a missing import": "import not_a_module_xyz\n\n\ndef test_it():\n    assert False\n",
    "uses a fixture that does not exist": "def test_it(no_such_fixture):\n    assert False\n",
    "fails with a TypeError": "def test_it():\n    len(5)\n",
    "is skipped": "import pytest\n\n\n@pytest.mark.skip\ndef test_it():\n    assert False\n",
    # A wrong-reason failure (RuntimeError) if the owner's token reached the test run.
    "fails unless GITHUB_TOKEN is unset": (
        "import os\n\n\ndef test_it():\n"
        "    if 'GITHUB_TOKEN' in os.environ:\n"
        "        raise RuntimeError('the owner token reached the test run')\n"
        "    assert 1 == 2\n"
    ),
}


def _red_check(*args: Any, **kwargs: Any) -> Any:
    """vidhi.services.red_check.red_check, imported when called (see the module docstring)."""
    return importlib.import_module("vidhi.services.red_check").red_check(*args, **kwargs)


@pytest.fixture
def state(git_repo: Path) -> dict[str, object]:
    """A repository with the example settings and a pytest runner, committed as the PR's base."""
    settings = git_repo / ".harness" / "project.toml"
    settings.write_text(settings.read_text(encoding="utf-8") + RUNNER, encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "base")
    return {"repo": git_repo, "base": git(git_repo, "rev-parse", "HEAD")}


def _repo(state: dict[str, object]) -> Path:
    """The scenario's repository."""
    repo = state["repo"]
    assert isinstance(repo, Path)
    return repo


def _write(repo: Path, path: str, body: str, message: str) -> None:
    """Write one file and commit it with this message."""
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)


@given("the owner's GITHUB_TOKEN is set")
def owner_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """The owner's own token is in the environment harness-step starts from."""
    monkeypatch.setenv("GITHUB_TOKEN", "owner-token-value")


@given(parsers.parse('a test file "{path}" that already passes, committed before the PR'))
def old_test(state: dict[str, object], path: str) -> None:
    """A passing test committed before the PR: the base moves past it."""
    _write(_repo(state), path, BODIES["already passes"], "old test")
    state["base"] = git(_repo(state), "rev-parse", "HEAD")


@given(parsers.parse('a new test file "{path}" whose test {behaviour}'))
def new_test(state: dict[str, object], path: str, behaviour: str) -> None:
    """The PR adds a test file whose one test behaves as named."""
    _write(_repo(state), path, BODIES[behaviour], f"Red: {behaviour}")


@given(parsers.parse('the PR adds a test "{name}" that {behaviour} to "{path}"'))
def extend_test(state: dict[str, object], name: str, behaviour: str, path: str) -> None:
    """The PR appends one test to a file that existed at base."""
    repo = _repo(state)
    assertion = "assert 1 == 2" if behaviour == "fails an assertion" else "assert True"
    body = (repo / path).read_text(encoding="utf-8") + f"\n\ndef {name}():\n    {assertion}\n"
    _write(repo, path, body, f"Red: {name}")


@given(
    parsers.parse(
        'a test file "{path}" with class "{cls}" whose "{name}" passes, committed before the PR'
    )
)
def old_class(state: dict[str, object], path: str, cls: str, name: str) -> None:
    """A test class with one passing test, committed before the PR."""
    _write(_repo(state), path, f"class {cls}:\n    def {name}(self):\n        assert True\n", "old")
    state["base"] = git(_repo(state), "rev-parse", "HEAD")


@given(parsers.parse('the PR adds class "{cls}" whose "{name}" already passes to "{path}"'))
def new_class(state: dict[str, object], cls: str, name: str, path: str) -> None:
    """The PR appends a second class whose test has the same name as the old one."""
    repo = _repo(state)
    body = (repo / path).read_text(encoding="utf-8")
    body += f"\n\nclass {cls}:\n    def {name}(self):\n        assert True\n"
    _write(repo, path, body, f"Red: {cls}")


@when("the red check runs on the PR's new tests")
def run_red_check(state: dict[str, object]) -> None:
    """Run the red check from the base commit to HEAD."""
    repo = _repo(state)
    state["result"] = _red_check(repo, load_project(repo), base=str(state["base"]))


def _problems(state: dict[str, object]) -> str:
    """The red check's problems, one per line."""
    return "\n".join(getattr(state["result"], "problems", []))


@then("the red check passes")
def red_passes(state: dict[str, object]) -> None:
    """Every new test failed for the right reason."""
    assert getattr(state["result"], "passed", None) is True, _problems(state)


@then(parsers.parse('the red check fails, naming "{first}" and "{second}"'))
def red_fails_naming_two(state: dict[str, object], first: str, second: str) -> None:
    """The red check failed, and its problems name both texts."""
    assert getattr(state["result"], "passed", None) is False
    assert first in _problems(state) and second in _problems(state), _problems(state)


@then(parsers.re(r'the red check fails, naming "(?P<text>[^"]+)"$'))
def red_fails_naming(state: dict[str, object], text: str) -> None:
    """The red check failed, and its problems name the text."""
    assert getattr(state["result"], "passed", None) is False
    assert text in _problems(state), _problems(state)


@then(parsers.parse('the red check does not name "{text}"'))
def red_does_not_name(state: dict[str, object], text: str) -> None:
    """No problem is about a test with this name (an old test the PR did not add)."""
    problems = _problems(state)
    assert f".{text}:" not in problems and f"::{text}:" not in problems, problems


# A spec with one criterion, and a scenario of that spec tagged with it (see approved).
COVERED_SPEC = "# 001: Example\n\n## Acceptance criteria\n\n- **AC1** It works.\n"
COVERING_SCENARIO = "@spec-001\nFeature: Example\n\n  @AC1\n  Scenario: It works\n    Given x\n"


class FakeClaude:
    """Stands in for Claude: a run that succeeds at once, without touching the files."""

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Return a successful result message."""
        return json.dumps({"type": "result", "subtype": "success", "num_turns": 3})


@given("Claude finishes the tests step with the owner's approval", target_fixture="github")
def approved(state: dict[str, object]) -> FakeGitHub:
    """A fake PR at the repository's HEAD, its base commit, and the owner's /approve-spec.

    The PR also delivers a one-criterion spec with a scenario tagged for it, because the tests
    step checks coverage before the red check; these scenarios are about the red check, so the
    coverage must pass.
    """
    _write(_repo(state), "specs/001-example.md", COVERED_SPEC, "Spec 001")
    _write(_repo(state), "backend/tests/example.feature", COVERING_SCENARIO, "Scenarios: 001")
    github = FakeGitHub(head_sha=git(_repo(state), "rev-parse", "HEAD"))
    github.base_sha = str(state["base"])
    github.post_as("the-owner", "/approve-spec")
    approve_plan(github)
    return github


@when(parsers.parse('the owner runs "harness-step tests {pr:d}" in the repository'))
def step_in_repo(github: FakeGitHub, state: dict[str, object], pr: int) -> None:
    """Run the tests step in the scenario's repository and keep its exit code and stderr."""
    repo = _repo(state)
    outcome = run_step(
        "tests",
        pr,
        PrContext(load_project(repo), github, frozenset({"the-owner"}), TRUSTED),
        ClaudeRun(FakeClaude(), repo=repo),
    )
    state["exit"], state["stderr"] = outcome.code, outcome.stderr


@then(parsers.parse('the step fails, naming "{text}"'))
def step_fails(state: dict[str, object], text: str) -> None:
    """The step failed and said why."""
    assert state["exit"] != 0
    assert text in str(state["stderr"])


@then("the step passes")
def step_passes(state: dict[str, object]) -> None:
    """The step succeeded; its stderr shows if not."""
    assert state["exit"] == 0, state["stderr"]


@then(parsers.parse('PR {pr:d} has a comment mentioning "{text}"'))
def comment_mentions(github: FakeGitHub, text: str) -> None:
    """Some comment on the PR names the text."""
    assert any(text in comment.body for comment in github.stored)
