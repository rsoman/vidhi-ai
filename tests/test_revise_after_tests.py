"""/revise-plan works after the tests are written, and the build goes through again (spec 083)."""

from dataclasses import replace
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub
from tests.plan_fakes import (
    APPROVE,
    APPROVED,
    CHALLENGED,
    OWNER,
    PLANNED,
    context,
    plan_pr,
    record,
    refusal,
    step,
)
from vidhi.core.document_parts import plan_problems
from vidhi.core.ledger import Finding
from vidhi.core.markers import Marker, read_markers
from vidhi.core.pipeline import PrState, next_move
from vidhi.core.plan_gate import revision_requests
from vidhi.core.project import Project, load_project
from vidhi.core.replan import Replan, replan, split_runs
from vidhi.core.replan import tests_to_redo as listed_in_plan
from vidhi.core.spec_approval import approve_again

TRUSTED = frozenset({BOT, OWNER})
APPROVERS = frozenset({OWNER})
TESTED = (BOT, record("tests"))
ASK = (OWNER, "/revise-plan\na")
REPLANNED = (BOT, record("plan", head="c2"))


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project from conftest."""
    return load_project(example_repo)


def _replan(github: FakeGitHub, *, approval: int | None, waiting: bool = False) -> Replan:
    """Where a revision stands, with the approval that counts being the nth comment."""
    comments = github.comments(7)
    return replan(
        comments,
        project="example",
        trusted=TRUSTED,
        approvers=APPROVERS,
        approval=None if approval is None else comments[approval],
        plan_review=True,
        waiting=waiting,
    )


def _runs(*steps: str) -> list[Marker]:
    """Finished run records of these steps."""
    return [
        marker
        for name in steps
        for marker in read_markers(record(name), kind="run", project="example")
    ]


BUILT = ("plan", "plan-challenge", "tests", "review-tests", "implement", "review", "qa")


def _state(**changed: object) -> PrState:
    """A built pull request whose revised plan is approved."""
    state = PrState(spec_approved=True, head="c2", plan_posted=True, plan_approved=True,
                    plan_challenged=True, revisions=1)  # fmt: skip
    return replace(state, **changed)  # pyright: ignore[reportArgumentType]


@pytest.mark.spec083_AC4
def test_revise_plan_is_accepted_after_the_tests() -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED, TESTED, ASK)
    found = revision_requests(
        github.comments(7), project="example", trusted=TRUSTED, approvers=APPROVERS
    )
    assert len(found.waiting) == 1
    assert found.refused == ()


@pytest.mark.spec083_AC4
def test_a_waiting_revision_is_replanning() -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED, TESTED, ASK)
    assert _replan(github, approval=None, waiting=True).replanning


@pytest.mark.spec083_AC5
def test_a_new_approval_cuts_and_an_unchanged_one_does_not() -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED, TESTED, ASK, REPLANNED, (OWNER, APPROVE))
    last = len(github.comments(7)) - 1
    changed = _replan(github, approval=last)
    assert changed.cut == github.comments(7)[-1].id
    assert (changed.revisions, changed.replanning) == (1, False)
    # The old approval still counts when the plan text did not change.
    assert _replan(github, approval=3).cut == 0


@pytest.mark.spec083_AC4
def test_a_revision_before_the_tests_changes_nothing_here() -> None:
    github = plan_pr(PLANNED, CHALLENGED, ASK, REPLANNED)
    assert _replan(github, approval=None, waiting=True) == Replan()


@pytest.mark.spec083_AC5
def test_the_plan_names_the_tests_to_redo() -> None:
    text = "## Tests to redo\n\n- `tests/test_a.py`: change\n- tests/test_b.py: remove\n"
    assert listed_in_plan(text) == {"tests/test_a.py": "change", "tests/test_b.py": "remove"}
    assert listed_in_plan("## Tests to redo\n\nNone.\n") == {}


@pytest.mark.spec083_AC5
def test_a_revised_plan_must_name_the_tests_to_redo() -> None:
    said = plan_problems("## For the owner\n", small=False, redo=True)
    assert "Tests to redo" in " ".join(said)


@pytest.mark.spec083_AC5
def test_only_the_build_stages_before_the_cut_are_superseded() -> None:
    github = plan_pr(
        PLANNED, TESTED, (BOT, record("review-tests")), (BOT, record("implement")), ASK, APPROVED
    )
    cut = github.comments(7)[-1].id
    kept = split_runs(github.comments(7), cut, redo=False, project="example",
                              trusted=TRUSTED)[1]  # fmt: skip
    assert [r.fields["step"] for r in kept] == ["implement"]
    redone = split_runs(github.comments(7), cut, redo=True, project="example",
                                trusted=TRUSTED)[1]  # fmt: skip
    assert [r.fields["step"] for r in redone] == ["tests", "review-tests", "implement"]


@pytest.mark.spec083_AC4
def test_replanning_goes_to_the_plan_even_with_frozen_tests() -> None:
    state = _state(records=_runs(*BUILT), revision_waiting=True, replanning=True,
                   plan_approved=False)  # fmt: skip
    assert next_move(state).step == "plan"


@pytest.mark.spec083_AC5
def test_listed_tests_are_written_again_before_any_fix() -> None:
    finding = Finding(
        "R1", "review", 1, True, "high", None, "c.py", 1, 1, "wrong", status="accepted"
    )
    state = _state(
        records=_runs("plan", "plan-challenge"),
        superseded=_runs("tests", "review-tests", "implement"),
        redo_tests=True,
        findings=(finding,),
    )
    assert next_move(state).step == "tests"


@pytest.mark.spec083_AC5
def test_with_no_tests_to_redo_the_build_runs_again() -> None:
    kept = [r for r in _runs("plan", "tests", "review-tests")]
    kept[-1].fields["freeze"] = "f1"
    state = _state(records=kept, superseded=_runs("implement", "review", "qa"))
    assert next_move(state).step == "implement"


@pytest.mark.spec083_AC5
def test_a_build_that_pushed_nothing_after_a_cut_counts_as_done() -> None:
    ran = _runs("tests", "review-tests", "implement")
    ran[1].fields["freeze"] = "f1"
    ran[-1].fields["head"] = "c2"
    ran[-1].fields["start"] = "c2"
    state = _state(records=ran, superseded=_runs("implement"))
    assert next_move(state).step == "review"


@pytest.mark.spec083_AC8
def test_the_first_rounds_after_a_revision_are_free() -> None:
    state = _state(records=_runs("review"), superseded=_runs("review"))
    assert not state.rounds_spent("review", extra=1)
    assert replace(state, revisions=0).rounds_spent("review") is True
    fixes = _state(records=_runs("fix"), superseded=_runs("fix"))
    assert not fixes.fix_rounds_spent()
    assert replace(fixes, revisions=0).fix_rounds_spent()


@pytest.mark.spec083_AC4
@pytest.mark.parametrize("name", ["implement", "triage", "fix", "review", "qa"])
def test_build_steps_wait_while_a_revision_is_waiting(project: Project, name: str) -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED, TESTED, ASK)
    assert "revised plan" in refusal(name, github, project)


@pytest.mark.spec083_AC4
def test_a_ready_pull_request_turns_to_draft(project: Project) -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED, TESTED, ASK)
    github.draft = False
    step("plan", project, github)
    assert github.draft


@pytest.mark.spec083_AC4
def test_a_changed_criterion_always_offers_revise_plan() -> None:
    stop = approve_again("AC1 changed.", plan_approved=True)
    assert "`/revise-plan`" in stop.why


@pytest.mark.spec083_AC4
def test_the_status_of_the_pipeline_reads_the_revision(project: Project) -> None:
    from vidhi.core.github import Issue
    from vidhi.services.pipeline_plan import read_state

    github = plan_pr(PLANNED, CHALLENGED, APPROVED, TESTED, ASK)
    ctx = context(project, github)
    state = read_state(ctx, Issue(1, (), "open"), github.pull_request(7))  # pyright: ignore[reportArgumentType]
    assert state.replanning
