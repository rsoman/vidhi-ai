"""A finding that only the owner can decide goes to the owner, not to the engineer (spec 056)."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from tests.conftest import write_settings
from tests.fakes import BOT
from tests.test_next_step import spec_finding
from tests.test_pipeline import OWNER, Hub, said
from tests.test_pipeline_moves import APPROVED, CHECKED, FROZEN, finding, run
from vidhi.core.context import PrContext
from vidhi.core.github import Comment
from vidhi.core.ledger import Finding, Ledger, LedgerError, save_ledger
from vidhi.core.pipeline import PrState, Trigger, next_move
from vidhi.core.project import load_project
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.owner_commands import (
    FindingMove,
    add_findings,
    load_ledger,
    mark_ready,
    move_finding,
)
from vidhi.services.pipeline import accept

ISSUE, PR = 1, 2
ROOT = Path(__file__).resolve().parents[1]
CHANGE = "The plan now names tests/test_a.py instead of tests/test_b.py."
ASKS = f"Comment `/dismiss R2` to let it stand or `/uphold R2` to have it undone (R2: {CHANGE})."


def question(finding_id: str = "R2", status: str = "open", *, blocking: bool = False) -> Finding:
    """A finding that asks the owner to decide."""
    base = finding(finding_id, status, blocking)
    history = () if status == "open" else ("open",)
    return replace(base, evidence=CHANGE, owner_decides=True, history=history)


@pytest.fixture
def hub() -> Hub:
    """A code PR of the pipeline."""
    hub = Hub()
    hub.add_issue(ISSUE, "ai:pipeline")
    hub.add_pr(PR, ISSUE)
    return hub


@pytest.fixture
def context(tmp_path: Path, hub: Hub) -> PrContext[Hub]:
    """The example project on that GitHub."""
    write_settings(tmp_path)
    return PrContext(load_project(tmp_path), hub, frozenset({OWNER}), frozenset({OWNER, BOT}))


def found(hub: Hub, *findings: Finding) -> None:
    """The findings list on the PR."""
    save_ledger(hub, pr=PR, ledger=Ledger(findings), project="example")


def comment(context: PrContext[Hub], body: str, author: str = OWNER) -> bool:
    """A comment arrives on the PR. True when it starts the work again."""
    number = context.github.create_comment(PR, body, author)
    return accept(context, Trigger("gate", PR, Comment(number, body, author), on_pr=True)).queued


def status(context: PrContext[Hub], finding_id: str = "R2") -> str:
    """The finding's status on the PR now."""
    return load_ledger(context.github, context.project, PR).get(finding_id).status


@pytest.mark.spec056_AC12
def test_the_owner_is_asked_and_no_step_runs() -> None:
    """The proof case: not even triage looks at it."""
    move = next_move(replace(CHECKED, findings=(question(),)))
    assert move.step is None
    assert ASKS in move.message
    assert "/run-next" not in move.message


@pytest.mark.spec056_AC12
@pytest.mark.parametrize("fresh", [True, False])
def test_it_is_asked_before_the_other_findings_are_worked_on(fresh: bool) -> None:
    """The owner answers first, so that one fix round can take everything."""
    others = (finding("R1", "accepted"), finding("R3", "open"), question("R4"), question())
    move = next_move(replace(CHECKED, findings=others), fresh=fresh)
    assert "`/dismiss R4`" in move.message
    assert ASKS in move.message
    assert "R1" not in move.message
    assert "R3" not in move.message


@pytest.mark.spec056_AC12
def test_a_dispute_is_shown_in_the_same_message() -> None:
    """One stop for all that waits for the owner."""
    state = replace(CHECKED, findings=(finding("R1", "disputed"), question()))
    message = next_move(state).message
    assert "`/uphold R1` to have it fixed" in message
    assert ASKS in message


@pytest.mark.spec056_AC12
def test_a_question_about_a_spec_waits_for_the_owner_too() -> None:
    """The product owner is not sent to answer it."""
    asked = replace(spec_finding("S1", "open", blocking=False), owner_decides=True)
    state = PrState(
        spec_approved=False,
        head="h2",
        spec_pr=True,
        records=[run("spec-review")],
        findings=(asked,),
    )
    move = next_move(state)
    assert move.step is None
    assert "`/dismiss S1` to let it stand" in move.message


@pytest.mark.spec056_AC12
def test_letting_it_stand_closes_it_and_the_next_step_runs(
    hub: Hub, context: PrContext[Hub]
) -> None:
    """The proof case: `/dismiss` carries on by itself."""
    found(hub, question())
    assert comment(context, "/dismiss R2")
    assert status(context) == "dismissed"
    assert "R2: open, now dismissed." in said(hub, PR)
    ledger = load_ledger(hub, context.project, PR)
    built = [*FROZEN, run("implement", "h1"), run("review")]
    assert next_move(replace(APPROVED, records=built, findings=ledger.findings)).step == "qa"


@pytest.mark.spec056_AC12
def test_having_it_undone_starts_a_fix_round(hub: Hub, context: PrContext[Hub]) -> None:
    """`/uphold` sends it to the engineer."""
    found(hub, question())
    assert comment(context, "/uphold R2")
    ledger = load_ledger(hub, context.project, PR)
    assert ledger.get("R2").status == "upheld"
    assert next_move(replace(CHECKED, findings=ledger.findings)).step == "fix"


@pytest.mark.spec056_AC12
def test_the_work_waits_for_the_last_answer(hub: Hub, context: PrContext[Hub]) -> None:
    """Two questions need two answers, in one comment or in two."""
    found(hub, question(), question("R3"))
    assert not comment(context, "/dismiss R2")
    assert comment(context, "/uphold R3")


@pytest.mark.spec056_AC12
def test_someone_elses_answer_changes_nothing(hub: Hub, context: PrContext[Hub]) -> None:
    """Only an approver decides."""
    found(hub, question())
    assert not comment(context, "/dismiss R2", "someone")
    assert status(context) == "open"


@pytest.mark.spec056_AC12
@pytest.mark.parametrize("given", ["accepted", "deferred", "disputed"])
def test_the_engineer_cannot_answer_for_the_owner(
    hub: Hub, context: PrContext[Hub], given: str
) -> None:
    """The team is told whose decision it is."""
    found(hub, question())
    outcome = move_finding(context, FindingMove("R2", given, "done"), pr=PR, role="engineer")
    assert outcome.code
    assert "Only the owner decides R2" in outcome.lines[0].text
    assert status(context) == "open"


@pytest.mark.spec056_AC12
def test_an_ordinary_finding_still_needs_a_dispute() -> None:
    """The owner's commands do not open for every finding."""
    with pytest.raises(LedgerError, match="only disputed findings"):
        Ledger((finding("R1", "open"),)).rule("R1", "dismissed", by=OWNER, reason="")


@pytest.mark.spec056_AC12
@pytest.mark.parametrize("step", ["triage", "fix"])
def test_on_the_computer_the_engineer_waits_too(
    hub: Hub, context: PrContext[Hub], step: str
) -> None:
    """The same rule without the pipeline."""
    found(hub, question(), finding("R1", "accepted"))
    refusal = gate_refusal(GateInput(step, context, PR, hub.comments(PR))) or ""
    assert "R2" in refusal
    assert "/dismiss" in refusal
    assert "/uphold" in refusal


@pytest.mark.spec056_AC12
def test_the_mark_comes_from_the_reviewer_and_stays(hub: Hub, context: PrContext[Hub]) -> None:
    """It is part of the finding when it is raised; a list saved before has none."""
    raised = {
        "id": "R2",
        "step": "review",
        "round": 1,
        "blocking": False,
        "confidence": "high",
        "rule": "AC1",
        "file": None,
        "line_start": None,
        "line_end": None,
        "evidence": CHANGE,
    }
    assert not Finding.from_dict(raised).owner_decides
    with pytest.raises(LedgerError):
        Finding.from_dict({**raised, "owner_decides": "yes"})
    text = json.dumps([{**raised, "owner_decides": True}])
    assert not add_findings(context, pr=PR, findings_json=text, changed={}).code
    assert load_ledger(hub, context.project, PR).get("R2").owner_decides
    # Saving and reading the answered finding keeps it valid.
    comment(context, "/uphold R2")
    ruled = load_ledger(hub, context.project, PR).move("R2", "resolved")
    assert Ledger.from_comment(ruled.to_comment("example"), project="example") == ruled


@pytest.mark.spec056_AC12
@pytest.mark.parametrize("skill", ["review", "spec-review", "qa"])
def test_each_review_is_told_when_to_ask_the_owner(skill: str) -> None:
    """The mark is for a change that is right or wrong only in the owner's eyes."""
    words = " ".join((ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8").split())
    assert '"owner_decides": true' in words
    assert "never to save work" in words


def ruled_after_two_tries(*, blocking: bool) -> PrState:
    """A spec question the owner had undone after the product owner had answered twice."""
    asked = replace(spec_finding("S5", "upheld", blocking), owner_decides=True, history=("open",))
    records = [run("spec-review"), run("spec-answer"), run("spec-answer")]
    return PrState(spec_approved=True, head="h2", spec_pr=True, records=records, findings=(asked,))


@pytest.mark.spec056_AC12
@pytest.mark.parametrize("blocking", [True, False])
@pytest.mark.parametrize("fresh", [True, False])
def test_an_upheld_spec_question_goes_back_to_the_product_owner(
    blocking: bool, fresh: bool
) -> None:
    """Earlier answers do not use up the owner's ruling."""
    assert next_move(ruled_after_two_tries(blocking=blocking), fresh=fresh).step == "spec-answer"


@pytest.mark.spec056_AC12
def test_a_ruling_earns_one_more_answer_only() -> None:
    """After a third try the blocking finding is the owner's to dismiss."""
    state = ruled_after_two_tries(blocking=True)
    state = replace(state, records=[*state.records, run("spec-answer")])
    move = next_move(state, fresh=True)
    assert move.step is None
    assert "/dismiss S5" in move.message


@pytest.mark.spec056_AC12
@pytest.mark.parametrize("step", ["plan", "tests", "implement", "review", "qa", "walkthrough"])
def test_on_the_computer_every_later_step_waits_for_the_owner(
    hub: Hub, context: PrContext[Hub], step: str
) -> None:
    """Not only the engineer's steps."""
    found(hub, question())
    refusal = gate_refusal(GateInput(step, context, PR, hub.comments(PR))) or ""
    assert "Only the owner can decide R2" in refusal


@pytest.mark.spec056_AC12
def test_an_open_question_keeps_the_pr_from_ready(hub: Hub, context: PrContext[Hub]) -> None:
    """An unanswered question is not a finished PR."""
    found(hub, question())
    outcome = mark_ready(hub, context.project, pr=PR, label=True)
    assert outcome.code
    assert "R2" in outcome.lines[0].text
