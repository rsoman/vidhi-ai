"""Faults found in review of the build that follows the plan (spec 083)."""

import json
from pathlib import Path

import pytest

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub, leave_result
from tests.plan_fakes import (
    APPROVED,
    CHALLENGED,
    OWNER,
    PLANNED,
    context,
    plan_pr,
    record,
    step,
)
from vidhi.core.gap import gap_standing
from vidhi.core.pipeline import PrState, next_move
from vidhi.core.project import Project, load_project
from vidhi.core.replan import Redo, bad_redo_lines, replan
from vidhi.services.gap import report
from vidhi.services.plan_refusal import dropped_redo
from vidhi.services.red_check import red_check
from vidhi.services.run_step import ClaudeRun, run_step

TRUSTED = frozenset({BOT, OWNER})
APPROVERS = frozenset({OWNER})
TESTED = (BOT, record("tests"))
FROZEN = (BOT, record("review-tests", freeze="f1"))
ASK = (OWNER, "/revise-plan\na")
GAP = json.dumps(
    {
        "question": "What happens when the save fails?",
        "recommended": "a",
        "problem": "The plan does not say.",
        "example": "The disk is full.",
        "choices": [
            {"answer": "a", "get": "an error", "cost": "a message"},
            {"answer": "b", "get": "a retry", "cost": "silence"},
        ],
    }
)


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project from conftest."""
    return load_project(example_repo)


def _gapped(*answers: tuple[str, str]) -> FakeGitHub:
    """A PR whose build stopped at a gap, with these comments after it."""
    github = plan_pr(PLANNED, CHALLENGED, APPROVED)
    report(github, "example", 7, GAP)  # pyright: ignore[reportArgumentType]
    github.post_as(BOT, record("implement", outcome="error"))
    for author, body in answers:
        github.post_as(author, body)
    return github


def _replan(github: FakeGitHub, *, waiting: bool, approval: int | None = None) -> bool:
    """Whether the PR is replanning."""
    comments = github.comments(7)
    return replan(
        comments,
        project="example",
        trusted=TRUSTED,
        approvers=APPROVERS,
        approval=None if approval is None else comments[approval],
        plan_review=True,
        waiting=waiting,
    ).replanning


@pytest.mark.spec083_AC4
def test_revise_plan_overrides_an_earlier_run_next() -> None:
    github = _gapped((OWNER, "/run-next"), (BOT, record("implement", outcome="error")), ASK)
    standing = gap_standing(github.comments(7), project="example", trusted=TRUSTED,
                            approvers=APPROVERS)  # fmt: skip
    assert (standing.waiting, standing.resume) == (False, "")


@pytest.mark.spec083_AC4
def test_a_request_posted_while_the_tests_ran_still_counts() -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED, ASK, TESTED)
    assert _replan(github, waiting=True)
    github.post_as(BOT, record("plan"))
    answered = github.comments(7)[-4].id
    github.post_as(BOT, f"<!-- harness-command v1 project=example comment={answered} -->")
    assert _replan(github, waiting=False)


@pytest.mark.spec083_AC4
def test_an_open_question_of_a_revision_stops_the_build() -> None:
    state = PrState(
        spec_approved=True, head="h", plan_posted=True, plan_approved=True, plan_challenged=True,
        replanning=True, revisions=1, plan_questions=(1,),
    )  # fmt: skip
    move = next_move(state)
    assert move.step is None
    assert "question" in move.message


@pytest.mark.spec083_AC2
def test_a_gap_turns_a_ready_pull_request_to_draft(project: Project) -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED)
    github.draft = False

    def gap() -> None:
        report(github, "example", 7, GAP)  # pyright: ignore[reportArgumentType]

    assert step("triage", project, github, during=gap) == 1
    assert github.draft


@pytest.mark.spec083_AC9
def test_a_decided_gap_must_be_named(project: Project) -> None:
    github = _gapped((OWNER, "/run-next"))
    outcome = run_step("implement", 7, context(project, github), ClaudeRun(_done(github)))
    assert outcome.code == 1
    assert "Decided by the builder" in " ".join(line.text for line in outcome.lines)
    github = _gapped((OWNER, "/run-next"))
    said = _done(github, "### Decided by the builder\n\nAn error is shown.")
    assert run_step("implement", 7, context(project, github), ClaudeRun(said)).code == 0


def _done(github: FakeGitHub, comment: str = ""):
    """A stand-in for a build that finishes, posting this comment."""
    from tests.plan_fakes import claude

    def run(command: list[str], env: dict[str, str]) -> str:
        if comment:
            github.post_as(BOT, comment)
        leave_result(github, "implement")
        return claude()(command, env)

    return run


@pytest.mark.spec083_AC8
def test_two_requests_for_one_revision_give_one_free_round() -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED, TESTED, ASK, ASK, (BOT, record("plan")))
    comments = github.comments(7)
    found = replan(comments, project="example", trusted=TRUSTED, approvers=APPROVERS,
                   approval=comments[-1], plan_review=True, waiting=False)  # fmt: skip
    assert found.revisions == 1


@pytest.mark.spec083_AC5
def test_a_redo_line_that_cannot_be_read_is_named() -> None:
    text = "## Tests to redo\n\n- tests/a.py - change\n- tests/b.py: add\n"
    assert bad_redo_lines(text) == ["- tests/a.py - change"]
    assert bad_redo_lines("## Tests to redo\n\nNone.\n") == []


def _commit(repo: Path, path: str, text: str) -> str:
    """Commit one file and give the commit's id."""
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", path)
    return git(repo, "rev-parse", "HEAD")


@pytest.mark.spec083_AC5
def test_a_listed_test_that_is_missing_or_unchanged_fails_the_redo(git_repo: Path) -> None:
    git(git_repo, "config", "user.email", "test@example.invalid")
    git(git_repo, "config", "user.name", "Test")
    freeze = _commit(git_repo, "backend/tests/test_a.py", "x = 1\n")
    redo = Redo(freeze, {"backend/tests/test_a.py": "change", "backend/tests/test_n.py": "add"})
    found = red_check(git_repo, load_project(git_repo), base=freeze, redo=redo)
    assert not found.passed
    said = " ".join(found.problems)
    assert "test_a.py" in said and "test_n.py" in said


def _approved_at(github: FakeGitHub, commit: str) -> None:
    """Approve the plan as it reads at this commit, and save the approval."""
    github.post_as(OWNER, "/approve-plan")
    approval = github.comments(7)[-1].id
    plan = "docs/plans/001-greeting.md"
    github.post_as(
        BOT,
        f"<!-- harness-plan-pin v1 project=example plan=1 approval={approval} head={commit} "
        f"files={plan} -->",
    )


@pytest.mark.spec083_AC5
def test_a_second_revision_may_not_drop_tests_still_to_redo(git_repo: Path) -> None:
    git(git_repo, "config", "user.email", "test@example.invalid")
    git(git_repo, "config", "user.name", "Test")
    plan = "docs/plans/001-greeting.md"
    listed = _commit(git_repo, plan, "## Tests to redo\n\n- tests/a.py: change\n")
    _commit(git_repo, plan, "## Tests to redo\n\nNone.\n")
    project = load_project(git_repo)

    def dropped(github: FakeGitHub) -> str:
        return " ".join(dropped_redo(context(project, github), 7, git_repo))

    # The first revision was approved and its tests are not reviewed again yet.
    github = plan_pr(PLANNED, TESTED, FROZEN, ASK, (BOT, record("plan")))
    _approved_at(github, listed)
    github.post_as(OWNER, "/revise-plan\nagain")
    assert "tests/a.py" in dropped(github)
    # Once they are reviewed again, the next revision starts a new list.
    github = plan_pr(PLANNED, TESTED, ASK, (BOT, record("plan")))
    _approved_at(github, listed)
    github.post_as(BOT, record("review-tests", freeze="f2"))
    github.post_as(OWNER, "/revise-plan\nagain")
    assert dropped(github) == ""


@pytest.mark.spec083_AC5
@pytest.mark.spec083_AC7
def test_a_plan_nobody_approves_may_not_drop_tests_still_to_redo(git_repo: Path) -> None:
    git(git_repo, "config", "user.email", "test@example.invalid")
    git(git_repo, "config", "user.name", "Test")
    plan = "docs/plans/001-greeting.md"
    _commit(git_repo, plan, "## Tests to redo\n\n- tests/a.py: change\n")
    _commit(git_repo, plan, "## Tests to redo\n\nNone.\n")
    github = plan_pr(PLANNED, TESTED, ASK, (BOT, record("plan")))
    found = dropped_redo(context(load_project(git_repo), github), 7, git_repo)
    assert "tests/a.py" in " ".join(found)


@pytest.mark.spec083_AC5
def test_a_revision_may_change_its_own_list_until_it_is_approved(git_repo: Path) -> None:
    github = plan_pr(PLANNED, TESTED, FROZEN, ASK, (BOT, record("plan")))
    assert dropped_redo(context(load_project(git_repo), github), 7, git_repo) == []
