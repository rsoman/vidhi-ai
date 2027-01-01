"""A build that meets a gap in the plan stops and asks (spec 083)."""

import json
from pathlib import Path

import pytest

from tests.fakes import FakeGitHub
from tests.plan_fakes import APPROVED, CHALLENGED, OWNER, PLANNED, bodies, context, plan_pr, record
from vidhi.core.box_commands import command_refusal, parse_call, takes_input
from vidhi.core.gap import gap_standing
from vidhi.core.pipeline import PrState, next_move
from vidhi.core.project import Project, load_project
from vidhi.services.gap import report
from vidhi.services.run_step import ClaudeRun, run_step

from .fakes import BOT

ASKED = {
    "question": "What happens when the save fails?",
    "recommended": "a",
    "why": "nothing is lost",
    "problem": "The plan says how to save, and nothing about a save that fails.",
    "example": "The disk is full when you press save.",
    "choices": [
        {"answer": "a", "get": "an error and your text kept", "cost": "one more message"},
        {"answer": "b", "get": "a silent retry", "cost": "you may not notice"},
    ],
}


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project from conftest."""
    return load_project(example_repo)


def _report(github: FakeGitHub, *, costly: bool = False, **changed: object) -> int:
    """Report a gap on PR 7 and give the exit code."""
    text = json.dumps({**ASKED, "costly": costly, **changed})
    return report(github, "example", 7, text).code  # pyright: ignore[reportArgumentType]


def _standing(github: FakeGitHub):
    """Where the gap on PR 7 stands."""
    return gap_standing(
        github.comments(7),
        project="example",
        trusted=frozenset({BOT, OWNER}),
        approvers=frozenset({OWNER}),
    )


@pytest.mark.spec083_AC2
def test_the_report_asks_one_question_that_can_be_read_cold() -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED)
    assert _report(github) == 0
    asked = github.comments(7)[-1].body
    parts = [
        "Your turn.",
        "What happens when the save fails?",
        "Recommended: `a`",
        "**Where we are:**",
        "**The problem:**",
        "**For example:**",
        "`b`. You get:",
        "Comment `/revise-plan` with your answer, or `/run-next` to let the builder decide.",
    ]
    places = [asked.index(part) for part in parts]
    assert places == sorted(places)


@pytest.mark.spec083_AC9
def test_a_costly_gap_does_not_offer_run_next() -> None:
    github = plan_pr()
    _report(github, costly=True)
    asked = github.comments(7)[-1].body
    assert "Comment `/revise-plan` with your answer." in asked
    assert "/run-next" not in asked


@pytest.mark.spec083_AC2
def test_a_report_with_something_missing_is_refused() -> None:
    github = plan_pr()
    before = len(github.comments(7))
    assert _report(github, example="") == 1
    assert _report(github, question="Say `/approve-plan`") == 1
    assert len(github.comments(7)) == before


@pytest.mark.spec083_AC2
def test_the_run_that_reports_a_gap_is_not_finished(project: Project) -> None:
    github = plan_pr(PLANNED, CHALLENGED, APPROVED)

    def claude(command: list[str], env: dict[str, str]) -> str:
        from tests.plan_fakes import claude as finish

        assert _report(github) == 0
        return finish()(command, env)

    outcome = run_step("implement", 7, context(project, github), ClaudeRun(claude))
    assert outcome.code == 1
    assert "gap in the plan" in " ".join(line.text for line in outcome.lines)
    assert "outcome=error" in bodies(github).split("harness-gap")[1]


@pytest.mark.spec083_AC2
def test_an_open_gap_stops_the_pipeline() -> None:
    state = PrState(spec_approved=True, head="h", gap_waiting=True)
    move = next_move(state, fresh=True)
    assert move.step is None
    assert "gap in the plan" in move.message


@pytest.mark.spec083_AC9
def test_run_next_lets_the_builder_decide() -> None:
    github = plan_pr()
    _report(github)
    github.post_as(BOT, record("implement", outcome="error"))
    assert _standing(github).waiting
    github.post_as("a-member", "/run-next")
    assert _standing(github).waiting
    github.post_as(OWNER, "/run-next")
    standing = _standing(github)
    assert not standing.waiting
    assert standing.resume == "implement"
    assert next_move(PrState(spec_approved=True, head="h", gap_resume="implement")).step == (
        "implement"
    )


@pytest.mark.spec083_AC9
def test_run_next_does_not_answer_a_costly_gap() -> None:
    github = plan_pr()
    _report(github, costly=True)
    github.post_as(OWNER, "/run-next")
    assert _standing(github).waiting


@pytest.mark.spec083_AC2
def test_revise_plan_answers_a_gap() -> None:
    github = plan_pr()
    _report(github, costly=True)
    github.post_as(OWNER, "/revise-plan a")
    standing = _standing(github)
    assert not standing.waiting
    assert standing.resume == ""


@pytest.mark.spec083_AC8
def test_a_fix_round_stopped_by_a_gap_is_given_back() -> None:
    github = plan_pr()
    _report(github)
    github.post_as(BOT, record("fix", outcome="error"))
    assert len(_standing(github).returned_runs) == 1


@pytest.mark.spec083_AC2
def test_the_container_may_report_a_gap() -> None:
    sent = (
        b'{"program":"harness-github","args":["plan-gap","7"],"input":"x","branch":"b",'
        b'"head":"","bundle":""}'
    )
    call = parse_call(sent)
    assert call is not None
    assert command_refusal(call) == ""
    assert takes_input(call.program, call.args)
