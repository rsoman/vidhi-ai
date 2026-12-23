"""An approval posted while QA still reads the spec waits for the result (spec 047)."""

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub, with_result
from tests.test_pipeline import Hub
from tests.test_qa_spec_review import _finding
from tests.test_review_on_github import _ok
from vidhi.core.context import PrContext
from vidhi.core.ledger import Ledger, save_ledger
from vidhi.core.project import Project, load_project
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.pipeline_plan import plan_feature
from vidhi.services.run_step import ClaudeRun, run_step

OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT})
APPROVE = "/approve-spec"
SPEC = "specs/001-greeting.md"
REPLY = (
    "Your approval came before QA's review finished, and Q1 is open. Approve again with "
    "`/approve-spec` once it is answered."
)


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project from conftest."""
    return load_project(example_repo)


def _review(
    project: Project, github: FakeGitHub, during: Callable[[], object], *, ok: bool = True
) -> None:
    """Run QA's spec review while this happens."""

    def claude(command: list[str], env: dict[str, str]) -> str:
        during()
        return _ok().stdout if ok else '{"type": "result", "subtype": "error_max_turns"}'

    context = PrContext(project, github, APPROVERS, TRUSTED)
    team = with_result(github, "spec-review", claude) if ok else claude
    run_step("spec-review", 7, context, ClaudeRun(team))


def _refusal(project: Project, github: FakeGitHub) -> str:
    """Why the plan step may not start, "" when it may."""
    context = PrContext(project, github, APPROVERS, TRUSTED)
    return gate_refusal(GateInput("plan", context, 7, github.comments(7))) or ""


def _replies(github: FakeGitHub) -> list[str]:
    """The first line of each reply about an early approval."""
    return [
        comment.body.splitlines()[0]
        for comment in github.comments(7)
        if "Your approval came before" in comment.body
    ]


def _keep(github: FakeGitHub, *findings: tuple[str, str, bool]) -> None:
    """Save these spec review findings: id, status and whether it blocks."""
    kept = tuple(_finding(i, status, blocking=blocking) for i, status, blocking in findings)
    save_ledger(github, pr=7, ledger=Ledger(kept), project="example")


@pytest.mark.spec047_AC9
@pytest.mark.parametrize("blocking", [True, False])
def test_an_early_approval_with_a_finding_open_is_answered_once(
    project: Project, blocking: bool
) -> None:
    github = FakeGitHub(files=[SPEC])

    def approve_then_find() -> None:
        github.post_as(OWNER, APPROVE)
        _keep(github, ("Q1", "open", blocking))

    _review(project, github, approve_then_find)
    assert _replies(github) == [REPLY]
    _review(project, github, lambda: None)
    assert _replies(github) == [REPLY]

    _keep(github, ("Q1", "resolved", blocking))
    refusal = _refusal(project, github)
    assert "Waiting for an approver's /approve-spec" in refusal
    assert "before QA's review finished" in refusal
    github.post_as(OWNER, APPROVE)
    assert _refusal(project, github) == ""


@pytest.mark.spec047_AC9
def test_several_open_findings_are_all_named(project: Project) -> None:
    github = FakeGitHub(files=[SPEC])
    github.post_as(OWNER, APPROVE)
    found = (("Q1", "open", True), ("Q2", "resolved", True), ("Q3", "open", False))
    _review(project, github, lambda: _keep(github, *found))
    assert "Q1, Q3 are open" in _replies(github)[0]
    assert "once they are answered" in _replies(github)[0]


@pytest.mark.spec047_AC9
def test_an_early_approval_counts_when_nothing_is_open(project: Project) -> None:
    github = FakeGitHub(files=[SPEC])
    _review(project, github, lambda: github.post_as(OWNER, APPROVE))
    assert _replies(github) == []
    assert _refusal(project, github) == ""


@pytest.mark.spec047_AC9
def test_an_unfinished_review_answers_no_approval(project: Project) -> None:
    github = FakeGitHub(files=[SPEC])
    github.post_as(OWNER, APPROVE)
    _review(project, github, lambda: _keep(github, ("Q1", "open", True)), ok=False)
    assert _replies(github) == []


@pytest.mark.spec047_AC9
def test_someone_elses_approval_gets_no_such_reply(project: Project) -> None:
    github = FakeGitHub(files=[SPEC])
    github.post_as("someone", APPROVE)
    _review(project, github, lambda: _keep(github, ("Q1", "open", True)))
    assert _replies(github) == []


@pytest.mark.spec047_AC9
@pytest.mark.parametrize("answered", [False, True])
def test_the_pipeline_and_the_gate_agree(project: Project, answered: bool) -> None:
    hub = Hub(files=[SPEC])
    hub.add_issue(1, "ai:pipeline")
    hub.add_pr(2, 1)
    approval = hub.create_comment(2, APPROVE, OWNER)
    record = "project=example role=qa step=spec-review round=1 outcome=ok head=h1"
    hub.create_comment(2, f"<!-- harness-run v1 {record} -->")
    if answered:
        hub.create_comment(2, f"<!-- harness-command v1 project=example comment={approval} -->")
    context = PrContext(project, hub, APPROVERS, TRUSTED)
    move = plan_feature(context, hub.issue(1), fresh=False).move
    assert (move.step == "plan") is not answered
    refusal = gate_refusal(GateInput("plan", context, 2, hub.comments(2)))
    assert (refusal is None) is not answered
