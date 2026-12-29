"""A plan approval holds while the plan's text is unchanged (spec 068)."""

from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub
from tests.plan_fakes import (
    APPROVE,
    APPROVED,
    CHALLENGED,
    CHANGED_PLAN,
    OWNER,
    PLAN,
    PLANNED,
    bodies,
    context,
    plan_pr,
    push,
    record,
    refusal,
    step,
)
from tests.test_plan_standing import plan_finding
from vidhi.core.ledger import Ledger, save_ledger
from vidhi.core.pipeline import PrState, next_move
from vidhi.core.project import Project, load_project
from vidhi.services.owner_commands import apply_owner_commands

REOPENS = "Your `/revise-plan` reopens the approved plan."
NOT_COUNTED = "This approval does not count"


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project from conftest."""
    return load_project(example_repo)


def _approved(project: Project, *more: tuple[str, str]) -> FakeGitHub:
    """A PR whose approval the harness has accepted and recorded."""
    github = plan_pr(PLANNED, CHALLENGED, APPROVED, *more)
    step("tests", project, github, ok=False)
    return github


@pytest.mark.spec068_AC1
def test_a_failed_tests_run_that_pushed_keeps_the_approval(project: Project) -> None:
    github = _approved(project)
    assert "harness-plan-pin" in bodies(github)
    push(github, "c2")
    assert refusal("tests", github, project) == ""
    assert "already read" in refusal("plan-challenge", github, project)


@pytest.mark.spec068_AC1
@pytest.mark.parametrize("outcome", ["ok", "error"])
def test_a_plan_run_that_changes_nothing_keeps_the_approval(project: Project, outcome: str) -> None:
    github = _approved(project)
    push(github, "c2")
    github.post_as(BOT, record("plan", "c2", outcome))
    assert refusal("tests", github, project) == ""


@pytest.mark.spec068_AC1
def test_an_open_finding_holds_the_tests_until_it_is_closed(project: Project) -> None:
    github = _approved(project)
    save_ledger(github, pr=7, ledger=Ledger((plan_finding(),)), project="example")
    assert "P1" in refusal("tests", github, project)
    github.post_as(OWNER, "/dismiss P1")
    apply_owner_commands(context(project, github), pr=7)
    assert refusal("tests", github, project) == ""


@pytest.mark.spec068_AC1
def test_a_waiting_revision_holds_the_tests(project: Project) -> None:
    github = _approved(
        project,
    )
    github.post_as(OWNER, "/revise-plan\nwhy one function?")
    assert "/revise-plan" in refusal("tests", github, project)


@pytest.mark.spec068_AC1
def test_an_approval_followed_by_a_revision_is_recorded(project: Project) -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED, (OWNER, "/revise-plan\nwhy?"))
    step("plan", project, github, ok=False)
    assert "harness-plan-pin" in bodies(github)
    assert NOT_COUNTED not in bodies(github)


@pytest.mark.spec068_AC2
def test_a_changed_plan_needs_the_challenge_and_approval_again(project: Project) -> None:
    github = _approved(project)
    push(github, "c2", "another plan")
    assert refusal("tests", github, project) == CHANGED_PLAN
    assert refusal("plan-challenge", github, project) == ""


@pytest.mark.spec068_AC2
def test_a_plan_changed_and_changed_back_counts_again(project: Project) -> None:
    github = _approved(project)
    push(github, "c2", "another plan")
    push(github, "c3")
    assert refusal("tests", github, project) == ""


@pytest.mark.spec068_AC3
def test_a_recorded_approval_gets_no_later_reply(project: Project) -> None:
    github = _approved(project)
    push(github, "c2", "another plan")
    step("tests", project, github, ok=False)
    step("plan", project, github, ok=False)
    assert NOT_COUNTED not in bodies(github)


@pytest.mark.spec068_AC3
def test_an_approval_before_the_challenge_still_gets_its_reply(project: Project) -> None:
    github = plan_pr(PLANNED, APPROVED)
    step("tests", project, github, ok=False)
    assert "the lead engineer has not read this plan yet" in bodies(github)
    assert "harness-plan-pin" not in bodies(github)


@pytest.mark.spec068_AC6
def test_revising_an_approved_plan_says_once_what_is_done_again(project: Project) -> None:
    github = _approved(project)
    github.post_as(OWNER, "/revise-plan\nwhy?")
    step("plan", project, github, ok=False)
    step("plan", project, github, ok=False)
    assert bodies(github).count(REOPENS) == 1


@pytest.mark.spec068_AC6
def test_revising_a_plan_nobody_approved_says_nothing(project: Project) -> None:
    github = plan_pr(PLANNED, CHALLENGED, (OWNER, "/revise-plan\nwhy?"))
    step("plan", project, github, ok=False)
    assert REOPENS not in bodies(github)


@pytest.mark.spec068_AC10
@pytest.mark.parametrize(("tested", "revise"), [(False, True), (True, False)])
def test_a_changed_criterion_says_the_plan_stays(tested: bool, revise: bool) -> None:
    runs = [] if not tested else [_marker("tests")]
    state = PrState(
        spec_approved=False,
        head="c1",
        spec_changes="AC1 changed after your approval.",
        plan_posted=True,
        plan_approved=True,
        records=runs,
    )
    message = next_move(state).message
    assert "The approved plan stays." in message
    assert ("Comment `/revise-plan` if it has to change." in message) is revise
    assert APPROVE not in message
    assert PLAN not in message


def _marker(name: str):
    """A finished run of a step as the next move reads it."""
    from vidhi.core.markers import Marker

    return Marker("run", "example", {"step": name, "outcome": "ok"})
