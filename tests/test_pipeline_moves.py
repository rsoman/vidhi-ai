"""The pipeline's next step, worked out from what is already on the PR (spec 011)."""

from dataclasses import replace

import pytest

from vidhi.core.ledger import Finding
from vidhi.core.markers import Marker
from vidhi.core.pipeline import PrState, next_move, read_trigger

HEAD = "h2"


def run(step: str, head: str = HEAD, outcome: str = "ok", freeze: str = "") -> Marker:
    """One run record."""
    fields: dict[str, int | float | str] = {"step": step, "head": head, "outcome": outcome}
    if freeze:
        fields["freeze"] = freeze
    return Marker(kind="run", project="ex", fields=fields)


def finding(finding_id: str, status: str, blocking: bool = True) -> Finding:
    """One ledger finding with the given status."""
    base = Finding.from_dict(
        {
            "id": finding_id,
            "step": "review",
            "round": 1,
            "blocking": blocking,
            "confidence": "high",
            "rule": "AC1",
            "file": None,
            "line_start": None,
            "line_end": None,
            "evidence": "x",
        }
    )
    return replace(base, status=status)


APPROVED = PrState(spec_approved=True, head=HEAD)
FROZEN = [run("tests", "h0"), run("review-tests", "h1", freeze="h1")]
BUILT = replace(APPROVED, records=[*FROZEN, run("implement", "h1")])
CHECKED = replace(BUILT, records=[*BUILT.records, run("review"), run("qa")])


@pytest.mark.spec011_AC6
def test_unapproved_acs_are_a_gate_the_pipeline_never_passes() -> None:
    move = next_move(PrState(spec_approved=False, head=HEAD))
    assert move.step is None
    assert "/approve-spec" in move.message


@pytest.mark.spec011_AC2
def test_a_spec_without_screens_goes_to_tests() -> None:
    assert next_move(APPROVED).step == "tests"


@pytest.mark.spec011_AC2
def test_a_spec_with_screens_stops_for_design() -> None:
    move = next_move(replace(APPROVED, screens=True))
    assert move.step is None
    assert "design" in move.message
    designed = replace(APPROVED, screens=True, design_posted=True, design_approved=True)
    assert next_move(designed).step == "tests"


@pytest.mark.spec011_AC5
@pytest.mark.parametrize(
    ("records", "step"),
    [
        ([run("tests", "h0")], "review-tests"),
        (FROZEN, "implement"),
        ([*FROZEN, run("implement", "h1")], "review"),
        ([*FROZEN, run("implement", "h1"), run("review")], "qa"),
        ([*FROZEN, run("implement", "h1"), run("review"), run("qa")], "walkthrough"),
    ],
)
def test_the_steps_follow_in_order(records: list[Marker], step: str) -> None:
    assert next_move(replace(APPROVED, records=records)).step == step


@pytest.mark.spec011_AC5
def test_open_findings_are_triaged_after_review_and_qa() -> None:
    assert next_move(replace(CHECKED, findings=(finding("R1", "open"),))).step == "triage"


@pytest.mark.spec011_AC5
def test_a_clean_pr_with_a_walkthrough_waits_for_the_merge() -> None:
    move = next_move(replace(CHECKED, walkthrough_heads=frozenset({HEAD})))
    assert move.step is None
    assert move.ready
    assert "merge" in move.message


@pytest.mark.spec011_AC3
def test_disputes_stop_until_every_one_is_ruled() -> None:
    findings = (finding("R1", "disputed"), finding("R2", "upheld"))
    move = next_move(replace(CHECKED, findings=findings))
    assert move.step is None
    assert "R1" in move.message
    ruled = (finding("R1", "dismissed"), finding("R2", "upheld"))
    assert next_move(replace(CHECKED, findings=ruled)).step == "fix"


@pytest.mark.spec011_AC3
def test_the_round_cap_stops_until_the_owner_grants_one_more() -> None:
    records = [*CHECKED.records, run("fix"), run("fix")]
    state = replace(CHECKED, records=records, findings=(finding("R1", "accepted"),), head="h9")
    stopped = next_move(state)
    assert stopped.step is None
    assert "/fix" in stopped.message
    assert next_move(replace(state, fixes=1)).step == "fix"


@pytest.mark.spec011_AC9
def test_a_step_that_changed_nothing_is_not_repeated_until_the_owner_restarts() -> None:
    state = replace(APPROVED, records=[*FROZEN, run("implement", HEAD)])
    assert next_move(state).step is None
    assert next_move(state, fresh=True).step == "implement"


@pytest.mark.spec011_AC5
def test_a_failed_run_does_not_count_as_done() -> None:
    state = replace(APPROVED, records=[run("tests", "h0", outcome="error")])
    assert next_move(state).step == "tests"


@pytest.mark.spec011_AC1
def test_a_bug_pr_is_checked_without_a_spec_gate() -> None:
    bug = PrState(spec_approved=False, bug=True, head=HEAD)
    assert next_move(bug).step == "bug-check"


@pytest.mark.spec011_AC1
def test_events_are_read_into_triggers() -> None:
    labelled = {
        "action": "labeled",
        "label": {"name": "ready"},
        "issue": {"number": 7},
        "sender": {"login": "owner"},
    }
    trigger = read_trigger("issues", labelled)
    assert trigger is not None
    assert (trigger.kind, trigger.number, trigger.comment.author) == ("ready", 7, "owner")
    comment = {
        "action": "created",
        "issue": {"number": 9, "pull_request": {}},
        "comment": {"id": 3, "body": "/fix", "user": {"login": "owner"}},
    }
    gate = read_trigger("issue_comment", comment)
    assert gate is not None
    assert (gate.kind, gate.number) == ("gate", 9)


@pytest.mark.spec011_AC4
@pytest.mark.parametrize("body", ["looks good", "I will /approve-spec later", "/fix this please"])
def test_other_comments_start_nothing(body: str) -> None:
    event = {
        "action": "created",
        "issue": {"number": 9, "pull_request": {}},
        "comment": {"id": 3, "body": body, "user": {"login": "owner"}},
    }
    assert read_trigger("issue_comment", event) is None
