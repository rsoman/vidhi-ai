"""Step definitions for features/ledger_command.feature (spec 002 AC19 to AC22)."""

import json
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.fakes import BOT, FakeGitHub
from vidhi.core.context import PrContext
from vidhi.core.ledger import Finding, Ledger, save_ledger
from vidhi.core.project import Project, load_project
from vidhi.services.owner_commands import FindingMove, add_findings, move_finding

scenarios("ledger_command.feature")

TRUSTED = frozenset({BOT, "the-owner"})


@pytest.fixture
def state() -> dict[str, object]:
    return {}


@given(
    parsers.parse('the example project on PR {pr:d} with head "{head}"'),
    target_fixture="github",
)
def example_pr(example_repo: Path, head: str, state: dict[str, object]) -> FakeGitHub:
    state["project"] = load_project(example_repo)
    return FakeGitHub(head_sha=head)


def _project(state: dict[str, object]) -> Project:
    project = state["project"]
    assert isinstance(project, Project)
    return project


def _finding(finding_id: str, rule: str | None, file: str | None = None, line: int | None = None):
    return {
        "id": finding_id,
        "step": "review",
        "round": 1,
        "blocking": True,
        "confidence": "high",
        "rule": rule,
        "file": file,
        "line_start": line,
        "line_end": line,
        "evidence": "example evidence",
    }


def _add(github: FakeGitHub, state: dict[str, object], finding: dict[str, object]) -> None:
    state["exit"] = add_findings(
        PrContext(_project(state), github, frozenset(), TRUSTED),
        pr=7,
        findings_json=json.dumps([finding]),
        changed={},
    ).code


@when(parsers.parse('the reviewer adds a blocking finding "{finding_id}" citing no rule'))
def add_no_rule(github: FakeGitHub, state: dict[str, object], finding_id: str) -> None:
    _add(github, state, _finding(finding_id, None))


@given(parsers.parse('the reviewer added a blocking finding "{finding_id}" citing "{rule}"'))
@when(parsers.parse('the reviewer adds a blocking finding "{finding_id}" citing "{rule}"'))
def add_with_rule(github: FakeGitHub, state: dict[str, object], finding_id: str, rule: str) -> None:
    _add(github, state, _finding(finding_id, rule))


@when(
    parsers.parse(
        'the reviewer adds a blocking finding "{finding_id}" citing "{rule}" on "{file}" '
        "line {line:d}"
    )
)
def add_on_line(
    github: FakeGitHub, state: dict[str, object], finding_id: str, rule: str, file: str, line: int
) -> None:
    _add(github, state, _finding(finding_id, rule, file, line))


@given(
    parsers.parse(
        'the ledger has "{finding_id}" citing "{rule}" on "{file}" line {line:d}, resolved'
    )
)
def resolved(github: FakeGitHub, finding_id: str, rule: str, file: str, line: int) -> None:
    old = Finding.from_dict(_finding(finding_id, rule, file, line))
    ledger = Ledger().add(old).move(finding_id, "accepted").move(finding_id, "resolved")
    save_ledger(github, pr=7, ledger=ledger, project="example")


@given(parsers.parse('the engineer moved "{finding_id}" to "{status}"'))
@when(parsers.parse('the engineer moves "{finding_id}" to "{status}"'))
def engineer_moves(
    github: FakeGitHub, state: dict[str, object], finding_id: str, status: str
) -> None:
    _move(github, state, finding_id, status, role="engineer")


@when(parsers.parse('an agent with role "{role}" moves "{finding_id}" to "{status}"'))
def agent_moves(
    github: FakeGitHub, state: dict[str, object], role: str, finding_id: str, status: str
) -> None:
    _move(github, state, finding_id, status, role=role)


@when(parsers.parse('the owner moves "{finding_id}" to "{status}"'))
def owner_moves(github: FakeGitHub, state: dict[str, object], finding_id: str, status: str) -> None:
    github.viewer = "the-owner"
    _move(github, state, finding_id, status, role=None)


@when(
    parsers.parse(
        'an agent without a role, signed in as the agent App, moves "{finding_id}" to "{status}"'
    )
)
def roleless_agent_moves(
    github: FakeGitHub, state: dict[str, object], finding_id: str, status: str
) -> None:
    github.viewer = BOT
    _move(github, state, finding_id, status, role=None)


def _move(
    github: FakeGitHub, state: dict[str, object], finding_id: str, status: str, *, role: str | None
) -> None:
    state["exit"] = move_finding(
        PrContext(_project(state), github, frozenset({"the-owner"}), frozenset()),
        FindingMove(finding_id, status, "done"),
        pr=7,
        role=role,
    ).code


def _saved(github: FakeGitHub) -> Ledger:
    for _, body in github.list_comments(7):
        ledger = Ledger.from_comment(body, project="example")
        if ledger is not None:
            return ledger
    raise AssertionError("no ledger comment")


@then(parsers.parse('the saved ledger shows "{finding_id}" as non-blocking'))
def shows_non_blocking(github: FakeGitHub, finding_id: str) -> None:
    assert not _saved(github).get(finding_id).blocking


@then(parsers.parse('the saved ledger shows "{finding_id}" as "{status}"'))
def shows_status(github: FakeGitHub, finding_id: str, status: str) -> None:
    assert _saved(github).get(finding_id).status == status


@then(parsers.parse("PR {pr:d} has {count:d} ledger comment with {findings:d} findings"))
def one_comment(github: FakeGitHub, count: int, findings: int) -> None:
    ledgers = [Ledger.from_comment(body, project="example") for _, body in github.list_comments(7)]
    found = [ledger for ledger in ledgers if ledger is not None]
    assert len(found) == count
    assert len(found[0].findings) == findings


@then("the command fails")
def command_fails(state: dict[str, object]) -> None:
    assert state["exit"] != 0


@then(parsers.parse('PR {pr:d} is labelled "{label}"'))
def labelled(github: FakeGitHub, label: str) -> None:
    assert label in github.labels


@then(parsers.parse('PR {pr:d} has a comment mentioning "{text}"'))
def comment_mentions(github: FakeGitHub, text: str) -> None:
    assert any(text in body for _, body in github.list_comments(7))
