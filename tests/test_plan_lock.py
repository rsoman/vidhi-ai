"""The tests step cannot change the approved plan, and says when it is wrong (spec 068)."""

import os
import subprocess
from pathlib import Path

import pytest

from tests.conftest import git
from tests.plan_fakes import APPROVED, CHALLENGED, PLAN, PLANNED, bodies, context, plan_pr
from tests.test_plan_approval_holds import _approved
from tests.test_team_github import Pulls, checkout  # noqa: F401 (a fixture)
from vidhi.core.box_commands import command_refusal, parse_call, takes_input
from vidhi.core.project import Project, load_project
from vidhi.services import plan_lock, team_github
from vidhi.services.plan_problem import report
from vidhi.services.run_step import ClaudeRun, run_step

REFUSED = (
    "The push is refused: the tests step cannot change the approved plan. Report what is wrong "
    "with it instead."
)


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project from conftest."""
    return load_project(example_repo)


def _commit(repo: Path, path: str, text: str) -> str:
    """Commit a file and give the commit's id."""
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text, encoding="utf-8")
    # A fresh machine, such as CI, has no name to commit under.
    git(repo, "config", "user.email", "test@example.invalid")
    git(repo, "config", "user.name", "Test")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", path)
    done = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def _locked(monkeypatch: pytest.MonkeyPatch, repo: Path) -> str:
    """Approve the plan at a commit and lock it, as harness-step does for the tests step."""
    approved = _commit(repo, PLAN, "the plan")
    monkeypatch.setenv("VIDHI_APPROVED_PLAN", approved)
    return approved


@pytest.mark.spec068_AC11
def test_a_push_that_changes_the_approved_plan_is_refused(
    checkout: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _locked(monkeypatch, checkout)
    _commit(checkout, PLAN, "another plan")
    outcome = team_github.push(Pulls(), checkout)
    assert outcome.code == 1
    assert REFUSED in outcome.lines[0].text


@pytest.mark.spec068_AC11
def test_tests_may_be_pushed_beside_an_unchanged_plan(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _locked(monkeypatch, git_repo)
    _commit(git_repo, "tests/test_a.py", "x = 1\n")
    assert plan_lock.refusal(git_repo, dict(os.environ)) == ""


@pytest.mark.spec068_AC11
def test_the_tests_step_is_given_the_approved_commit(project: Project) -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED)
    seen: dict[str, str] = {}

    def run(command: list[str], env: dict[str, str]) -> str:
        seen.update(env)
        return ""

    run_step("tests", 7, context(project, github), ClaudeRun(run))
    assert seen["VIDHI_APPROVED_PLAN"] == "c1"


@pytest.mark.spec068_AC12
def test_a_reported_plan_problem_leaves_the_tests_step_unfinished(project: Project) -> None:
    github = _approved(project)

    def run(command: list[str], env: dict[str, str]) -> str:
        assert report(github, "example", 7, "promise 3 cannot be tested").code == 0  # pyright: ignore[reportArgumentType]
        from tests.plan_fakes import claude

        return claude()(command, env)

    outcome = run_step("tests", 7, context(project, github), ClaudeRun(run))
    said = " ".join(line.text for line in outcome.lines)
    assert outcome.code == 1
    assert (
        "The tests step did not finish: the plan is wrong: promise 3 cannot be tested. Comment "
        "`/revise-plan` to change the plan, or `/run-next` to go on with the approved one."
    ) in said
    assert "step=tests" in bodies(github).split("harness-plan-problem")[1]
    assert "outcome=error" in bodies(github).split("harness-plan-problem")[1]


@pytest.mark.spec068_AC12
def test_the_container_may_report_a_plan_problem() -> None:
    sent = (
        b'{"program":"harness-github","args":["plan-problem","7"],"input":"x","branch":"b",'
        b'"head":"","bundle":""}'
    )
    call = parse_call(sent)
    assert call is not None
    assert command_refusal(call) == ""
    assert takes_input(call.program, call.args)


@pytest.mark.spec068_AC11
def test_a_challenge_waits_when_the_checkout_holds_another_plan(git_repo: Path) -> None:
    old = _commit(git_repo, PLAN, "the plan")
    _commit(git_repo, PLAN, "another plan")
    github = plan_pr(PLANNED)
    github.head_sha = old
    run = ClaudeRun(lambda command, env: "", repo=git_repo)
    outcome = run_step("plan-challenge", 7, context(load_project(git_repo), github), run)
    assert outcome.code == 1
    assert "differ from the PR's latest commit" in outcome.lines[-1].text
    assert bodies(github).count("harness-run") == 1


@pytest.mark.spec068_AC11
def test_a_new_plan_file_is_refused_too(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _locked(monkeypatch, git_repo)
    _commit(git_repo, "docs/plans/001-extra.md", "more\n")
    assert plan_lock.refusal(git_repo, dict(os.environ)) == REFUSED
