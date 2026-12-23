"""The harness itself shows how the new tests fail (spec 049)."""

import json
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub, approve_plan, leave_result
from tests.test_review_on_github import _ok
from vidhi.core.context import PrContext
from vidhi.core.project import load_project
from vidhi.core.red_output import red_output
from vidhi.services.run_step import ClaudeRun, run_step

OWNER = "the-owner"
RUNNER = f"""
[[runners]]
prefix = "tests/"
cwd = "."
command = [{json.dumps(sys.executable)}, "-m", "pytest", "-q", "-p", "no:cacheprovider", "{{path}}"]
junit = ["--junitxml", "{{junit}}"]
"""
SPEC = "# 001: Example\n\n## Acceptance criteria\n\n- **AC1** It works.\n"
SCENARIO = "@spec-001\nFeature: Example\n\n  @AC1\n  Scenario: It works\n    Given x\n"


def _test(value: int) -> str:
    """A test file whose test fails and names this value."""
    return f'def test_it():\n    """Test."""\n    assert {value} == 0\n'


@pytest.fixture
def repo(git_repo: Path) -> Path:
    """The example project with a pytest runner, committed as the PR's base."""
    settings = git_repo / ".harness" / "project.toml"
    settings.write_text(settings.read_text(encoding="utf-8") + RUNNER, encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-qm", "base")
    return git_repo


@pytest.fixture
def github(repo: Path) -> FakeGitHub:
    """A PR with an approved spec and plan."""
    head = git(repo, "rev-parse", "HEAD")
    github = FakeGitHub(head_sha=head, base_sha=head)
    github.post_as(OWNER, "/approve-spec")
    approve_plan(github)
    return github


def _push(repo: Path, github: FakeGitHub, files: dict[str, str]) -> None:
    """Commit these files and make the commit the PR's current one."""
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Work")
    github.head_sha = git(repo, "rev-parse", "HEAD")


def _step(step: str, repo: Path, github: FakeGitHub, during: Callable[[], object]) -> int:
    """Run one step while this happens."""

    def claude(command: list[str], env: dict[str, str]) -> str:
        during()
        if step == "bug-check":
            leave_result(github, step)
        return _ok().stdout

    context = PrContext(load_project(repo), github, frozenset({OWNER}), frozenset({BOT, OWNER}))
    return run_step(step, 7, context, ClaudeRun(claude, repo=repo)).code


def _shown(github: FakeGitHub) -> str:
    """The one comment with the failing output."""
    [body] = [c.body for c in github.comments(7) if "harness-red-output" in c.body]
    return body


FEATURE = {"specs/001-example.md": SPEC, "backend/tests/example.feature": SCENARIO}


@pytest.mark.spec049_AC1
def test_one_comment_always_shows_the_latest_failing_output(repo: Path, github: FakeGitHub) -> None:
    first = {**FEATURE, "tests/test_new.py": _test(41)}
    assert _step("tests", repo, github, lambda: _push(repo, github, first)) == 0
    assert "assert 41 == 0" in _shown(github)
    assert "test_it" in _shown(github)
    again = {"tests/test_new.py": _test(42)}
    assert _step("triage", repo, github, lambda: _push(repo, github, again)) == 0
    assert "assert 42 == 0" in _shown(github)
    assert "41" not in _shown(github)


@pytest.mark.spec049_AC1
def test_the_output_is_shown_even_when_a_criterion_has_no_test(
    repo: Path, github: FakeGitHub
) -> None:
    files = {"specs/001-example.md": SPEC, "tests/test_new.py": _test(41)}
    assert _step("tests", repo, github, lambda: _push(repo, github, files)) == 1
    assert "assert 41 == 0" in _shown(github)


@pytest.mark.spec049_AC1
def test_a_triage_after_the_build_leaves_the_output_alone(repo: Path, github: FakeGitHub) -> None:
    files = {**FEATURE, "tests/test_new.py": _test(41)}
    _step("tests", repo, github, lambda: _push(repo, github, files))
    fields = "project=example role=x step=implement round=1 outcome=ok head=h"
    github.create_comment(7, f"<!-- harness-run v1 {fields} -->")
    passing = {"tests/test_new.py": _test(0)}
    assert _step("triage", repo, github, lambda: _push(repo, github, passing)) == 0
    assert "assert 41 == 0" in _shown(github)


@pytest.mark.spec049_AC1
def test_a_bugs_first_test_is_shown_before_it_is_checked(repo: Path, github: FakeGitHub) -> None:
    _push(repo, github, {"tests/test_bug.py": _test(43)})
    seen: list[str] = []
    assert _step("bug-check", repo, github, lambda: seen.append(_shown(github))) == 0
    assert "assert 43 == 0" in seen[0]


@pytest.mark.spec049_AC1
def test_by_hand_from_another_branch_shows_nothing_wrong(repo: Path, github: FakeGitHub) -> None:
    github.head_sha = "f" * 40
    assert _step("bug-check", repo, github, lambda: None) == 0
    assert "harness-red-output" not in "".join(c.body for c in github.comments(7))


@pytest.mark.spec049_AC1
def test_the_output_cannot_break_the_comment_or_show_a_secret() -> None:
    token = "ghp_" + "a" * 40
    text = red_output([("t.py::a", f"```\n<!-- harness-ledger v1 project=x -->\n{token}\n```")])
    assert token not in text
    assert "<!--" not in text
    assert "\n````" in text


@pytest.mark.spec049_AC1
def test_a_very_long_output_is_cut_and_says_so() -> None:
    text = red_output([(f"t.py::t{n}", "x" * 30_000) for n in range(9)])
    assert len(text) < 60_000
    assert "cut" in text
    assert all(f"t.py::t{n}" in text for n in range(9))
    assert "cut" not in red_output([("t.py::a", "short")])
