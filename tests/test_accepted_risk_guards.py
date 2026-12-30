"""The ways a risk could be accepted without the owner seeing or choosing it, found by the
independent review and QA."""

import json
from pathlib import Path

import pytest

from tests.fakes import BOT
from tests.plan_fakes import (
    APPROVE,
    CHALLENGED,
    OWNER,
    PLANNED,
    bodies,
    context,
    plan_pr,
    push,
    record,
    step,
)
from tests.test_accepted_risk import HARM, World, challenge, listed, proposed
from tests.test_plan_standing import plan_finding
from vidhi.core.outcome import Outcome
from vidhi.core.project import load_project
from vidhi.services import risks
from vidhi.services.owner_commands import add_findings, apply_owner_commands, mark_ready
from vidhi.services.plan import refused_plan_comment


@pytest.fixture
def world(example_repo: Path) -> World:
    """A PR with a plan the lead engineer read and the finding P1."""
    github = plan_pr(PLANNED, CHALLENGED, findings=(plan_finding(),))
    return World(load_project(example_repo), github)


def approve(world: World, text: str = APPROVE) -> None:
    """Comment as the approver and let the tests step look at it."""
    world.github.post_as(OWNER, text)
    step("tests", world.project, world.github, ok=False)


@pytest.mark.parametrize(
    "extra",
    [
        {"status": "dismissed", "harm": "x", "history": ["proposed"]},
        {"status": "proposed", "harm": "x"},
    ],
)
def test_a_new_finding_cannot_arrive_as_a_risk(world: World, extra: dict[str, object]) -> None:
    data = {**plan_finding("P2").as_data(), **extra}
    outcome = add_findings(
        context(world.project, world.github), pr=7, findings_json=json.dumps([data]), changed={}
    )
    assert outcome.code == 1
    assert [f.id for f in world.ledger().findings] == ["P1"]


@pytest.mark.parametrize("status", ["open", "resolved"])
def test_the_harm_line_goes_when_a_risk_is_withdrawn(world: World, status: str) -> None:
    world.save(proposed())
    world.move(status, role="lead-engineer")
    assert (world.finding().status, world.finding().harm) == (status, "")


def test_a_harm_line_changed_after_the_list_is_not_accepted(world: World) -> None:
    listed(world, proposed())
    world.move("open")
    world.move("proposed", harm="every user loses their data")
    approve(world)
    assert world.finding().status == "proposed"


def test_an_approval_with_an_uphold_below_it_does_not_count(world: World) -> None:
    listed(world, proposed(), proposed("P2"))
    approve(world, f"{APPROVE}\n/uphold P2")
    assert world.finding("P2").status == "proposed"
    assert "Comment each command on its own" in bodies(world.github)


def test_an_uphold_not_yet_applied_is_not_overtaken_by_the_approval(world: World) -> None:
    listed(world, proposed())
    world.github.post_as(OWNER, "/uphold P1")
    world.github.post_as(OWNER, APPROVE)
    refused_plan_comment(context(world.project, world.github), 7, world.github.comments(7)[-1])
    assert world.finding().status == "upheld"
    apply_owner_commands(context(world.project, world.github), pr=7)
    assert world.finding().status == "upheld"


def test_a_security_mark_reopens_an_accepted_risk(world: World) -> None:
    listed(world, proposed())
    approve(world)
    world.security("lead-engineer")
    finding = world.finding()
    assert (finding.status, finding.security, finding.harm) == ("open", True, "")
    assert mark_ready(world.github, world.project, pr=7, label=False).code == 1


def test_an_unfinished_challenge_keeps_the_security_mark(world: World) -> None:
    listed(world, proposed())
    push(world.github, "c9", "a changed plan")
    world.github.post_as(BOT, record("plan", "c9"))
    step(
        "plan-challenge",
        world.project,
        world.github,
        during=lambda: world.security("lead-engineer"),
        ok=False,
    )
    world.github.post_as(OWNER, APPROVE)
    assert (world.finding().status, world.finding().security) == ("open", True)


def test_an_unlisted_risk_is_the_reason_given_before_any_other(world: World) -> None:
    world.save(proposed())
    world.github.create_comment(
        7, "The plan misses: Approaches.\n<!-- harness-plan-incomplete v1 project=example -->"
    )
    approve(world)
    assert "was not in the list you were shown" in bodies(world.github)


def test_the_ready_check_says_how_to_settle_a_proposed_risk(world: World) -> None:
    world.save(proposed())
    outcome = mark_ready(world.github, world.project, pr=7, label=False)
    said = " ".join(line.text for line in outcome.lines)
    assert "/approve-plan" in said
    assert "/defer" not in said


def test_a_harm_line_with_any_line_break_is_refused(world: World) -> None:
    world.move("proposed", harm="one\u2028two")
    assert (world.code, world.finding().status) == (1, "open")


def test_the_list_says_how_to_have_several_handled(world: World) -> None:
    listed(world, proposed(), proposed("P2", HARM))
    found = [c.body for c in world.github.comments(7) if "harness-risks" in c.body][-1]
    assert "`/uphold P1, P2`" in found


def test_a_challenge_that_marks_security_still_finishes(world: World) -> None:
    world.save(proposed())
    assert challenge(world, "### Risk P1\n\nIt is about security.\n") == 0


@pytest.mark.parametrize("line", ["but /uphold P1", "/uphold\tP1"])
def test_an_approval_naming_uphold_anywhere_below_does_not_count(world: World, line: str) -> None:
    listed(world, proposed())
    approve(world, f"{APPROVE}\n{line}")
    assert world.finding().status == "proposed"


def test_a_ruling_that_cannot_be_applied_stops_the_approval(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed(world, proposed())
    world.github.post_as(OWNER, "/uphold P1")
    world.github.post_as(OWNER, APPROVE)
    monkeypatch.setattr(risks, "apply_owner_commands", lambda *_, **__: Outcome(code=1))
    refused_plan_comment(context(world.project, world.github), 7, world.github.comments(7)[-1])
    assert world.finding().status == "proposed"


def test_the_ready_check_names_both_ways_when_both_are_left(world: World) -> None:
    world.save(proposed(), plan_finding("P2"))
    said = " ".join(
        line.text for line in mark_ready(world.github, world.project, pr=7, label=False).lines
    )
    assert "/approve-plan" in said
    assert "/defer" in said
