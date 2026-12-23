"""The checks that read run records answer the same whether or not a record shows its figures."""

from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub
from tests.test_pipeline import Hub
from vidhi.core.context import PrContext
from vidhi.core.project import Project, load_project
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.pipeline_plan import first_move, plan_feature

OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
FIGURES = " 2 min 5 s, 12 turns, estimated cost $0.40."


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project."""
    return load_project(example_repo)


def _record(step: str, shown: str, head: str = "h1") -> str:
    """A finished run record, with or without the figures on its first line."""
    fields = f"project=example role=x step={step} round=1 outcome=ok head={head}"
    return f"Run record: `{step}` round 1 by x, ok.{shown}\n<!-- harness-run v1 {fields} -->"


@pytest.mark.spec050_AC12
@pytest.mark.parametrize("shown", ["", FIGURES])
def test_a_bug_is_reproduced_after_its_triage(project: Project, shown: str) -> None:
    github = FakeGitHub()
    github.create_comment(7, _record("bug", shown))
    context = PrContext(project, github, APPROVERS, TRUSTED)
    gate = GateInput("bug-repro", context, 7, github.comments(7))
    assert gate_refusal(gate) is None


@pytest.mark.spec050_AC12
@pytest.mark.parametrize("shown", ["", FIGURES])
def test_qa_starts_after_a_clean_review(project: Project, shown: str) -> None:
    github = FakeGitHub(head_sha="h1")
    github.create_comment(7, _record("review", shown))
    context = PrContext(project, github, APPROVERS, TRUSTED)
    gate = GateInput("qa", context, 7, github.comments(7), head="h1")
    assert gate_refusal(gate) is None


@pytest.mark.spec050_AC12
@pytest.mark.parametrize("shown", ["", FIGURES])
def test_the_pipeline_chooses_the_same_next_step(project: Project, shown: str) -> None:
    hub = Hub()
    hub.add_issue(1, "ai:pipeline")
    hub.add_pr(2, 1)
    hub.create_comment(2, "/approve-spec", OWNER)
    for step in ("plan", "tests"):
        hub.create_comment(2, _record(step, shown, head="h0"))
    context = PrContext(project, hub, APPROVERS, TRUSTED)
    assert plan_feature(context, hub.issue(1), fresh=False).move.step == "review-tests"


@pytest.mark.spec050_AC12
@pytest.mark.parametrize("shown", ["", FIGURES])
def test_a_triaged_bug_goes_on_to_its_reproduction(project: Project, shown: str) -> None:
    hub = Hub()
    hub.add_issue(1, "bug")
    hub.create_comment(1, _record("bug", shown))
    context = PrContext(project, hub, APPROVERS, TRUSTED)
    assert first_move(context, hub.issue(1)).step == "bug-repro"
