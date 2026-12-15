"""Step definitions for features/ledger.feature (spec 002 AC22)."""

from dataclasses import dataclass, field

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from vidhi.core.ledger import Finding, Ledger, LedgerError, save_ledger
from vidhi.core.markers import read_ledger

scenarios("ledger.feature")

PROJECT = "example"


@dataclass
class FakeComments:
    """In-memory stand-in for a PR's comments on GitHub."""

    bodies: dict[int, str] = field(default_factory=dict[int, str])

    def list_comments(self, pr: int) -> list[tuple[int, str]]:
        return sorted(self.bodies.items())

    def create_comment(self, pr: int, body: str) -> int:
        new_id = len(self.bodies) + 1
        self.bodies[new_id] = body
        return new_id

    def update_comment(self, comment_id: int, body: str) -> None:
        self.bodies[comment_id] = body


def finding(finding_id: str, *, blocking: bool = True, bug: bool = False) -> Finding:
    return Finding(
        id=finding_id,
        step="review",
        round=1,
        blocking=blocking,
        confidence="high",
        rule="AC3",
        file="backend/src/app/words.py",
        line_start=10,
        line_end=12,
        evidence="returns 500 for an empty word",
        bug=bug,
    )


@pytest.fixture
def state() -> dict[str, object]:
    return {}


@given(parsers.parse('a ledger with an open blocking finding "{finding_id}"'))
def ledger_with_open(state: dict[str, object], finding_id: str) -> None:
    state["ledger"] = Ledger().add(finding(finding_id))


def _ledger(state: dict[str, object]) -> Ledger:
    ledger = state["ledger"]
    assert isinstance(ledger, Ledger)
    return ledger


def _try(state: dict[str, object], change: object) -> None:
    try:
        state["ledger"] = change() if callable(change) else change
    except LedgerError as error:
        state["error"] = str(error)


@given(parsers.parse('"{finding_id}" was dismissed'))
def was_dismissed(state: dict[str, object], finding_id: str) -> None:
    state["ledger"] = _ledger(state).move(finding_id, "disputed").move(finding_id, "dismissed")


@when(parsers.parse('"{finding_id}" moves through "{moves}"'))
def moves_through(state: dict[str, object], finding_id: str, moves: str) -> None:
    ledger = _ledger(state)
    for status in moves.split(", "):
        ledger = ledger.move(finding_id, status)
    state["ledger"] = ledger


@when(parsers.parse('"{finding_id}" is moved to "{status}"'))
def moved_to(state: dict[str, object], finding_id: str, status: str) -> None:
    ledger = _ledger(state)
    _try(state, lambda: ledger.move(finding_id, status))


@when("a finding without an id is added")
def add_without_id(state: dict[str, object]) -> None:
    ledger = _ledger(state)
    _try(state, lambda: ledger.add_dict({"step": "review", "round": 1, "blocking": True}))


@when(parsers.parse('a finding with "{name}" set to {value} is added'))
def add_wrong_type(state: dict[str, object], name: str, value: str) -> None:
    import json

    data = {
        "id": "R2",
        "step": "review",
        "round": 1,
        "blocking": True,
        "confidence": "high",
        "rule": "AC3",
        "file": None,
        "line_start": None,
        "line_end": None,
        "evidence": "x",
    }
    data[name] = json.loads(value)
    ledger = _ledger(state)
    _try(state, lambda: ledger.add_dict(data))


@then(parsers.parse('"{finding_id}" has history "{history}"'))
def has_history(state: dict[str, object], finding_id: str, history: str) -> None:
    """The statuses the finding passed through before its current one, oldest first."""
    assert _ledger(state).get(finding_id).history == tuple(history.split(", "))


@then("the history survives saving and reading the ledger")
def history_round_trip(state: dict[str, object]) -> None:
    """Writing the ledger comment and reading it back keeps every finding's history."""
    ledger = _ledger(state)
    assert Ledger.from_comment(ledger.to_comment("example"), project="example") == ledger


@then(parsers.parse('"{finding_id}" has status "{status}"'))
@then(parsers.parse('"{finding_id}" still has status "{status}"'))
def has_status(state: dict[str, object], finding_id: str, status: str) -> None:
    assert _ledger(state).get(finding_id).status == status


@then(parsers.parse('the change is refused with a message mentioning "{text}"'))
def refused(state: dict[str, object], text: str) -> None:
    assert text in str(state.get("error", ""))


@given("a PR with no ledger comment", target_fixture="comments")
def no_ledger_comment() -> FakeComments:
    return FakeComments({1: "Looks good to me."})


@given(parsers.parse('a PR with a ledger comment of project "{other}"'), target_fixture="comments")
def other_project_comment(state: dict[str, object], other: str) -> FakeComments:
    return FakeComments({1: Ledger().to_comment(other)})


@when("the ledger is saved")
def saved(state: dict[str, object], comments: FakeComments) -> None:
    save_ledger(comments, pr=7, ledger=_ledger(state), project=PROJECT)


def _ledger_comments(comments: FakeComments, project: str) -> list[str]:
    return [body for _, body in comments.list_comments(7) if read_ledger(body, project=project)]


@then(parsers.parse("the PR has {count:d} ledger comment"))
def ledger_comment_count(comments: FakeComments, count: int) -> None:
    assert len(_ledger_comments(comments, PROJECT)) == count


@then(parsers.parse('the PR has {count:d} ledger comment for project "{project}"'))
def ledger_comment_count_for(comments: FakeComments, count: int, project: str) -> None:
    assert len(_ledger_comments(comments, project)) == count


@then(parsers.parse('the saved ledger shows "{finding_id}" as "{status}"'))
def saved_shows(comments: FakeComments, finding_id: str, status: str) -> None:
    (body,) = _ledger_comments(comments, PROJECT)
    saved_ledger = Ledger.from_comment(body, project=PROJECT)
    assert saved_ledger is not None
    assert saved_ledger.get(finding_id).status == status
