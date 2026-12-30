"""The fix step records what it answers, and the review after it is told the check is scoped."""

import json
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub
from tests.test_pipeline_moves import finding
from vidhi.core.context import PrContext
from vidhi.core.ledger import Ledger, save_ledger
from vidhi.core.project import Project, load_project
from vidhi.core.run_record import read_run_records
from vidhi.services.run_step import ClaudeRun, run_step

RESULT = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "num_turns": 2,
    "modelUsage": {"claude-opus-5-5": {"inputTokens": 10, "outputTokens": 5}},
}


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project."""
    return load_project(example_repo)


def _run(step: str, project: Project, github: FakeGitHub, seen: list[str]) -> object:
    """Run a step on PR 7 with a stand-in Claude that notes the prompt it was given."""

    def claude(command: list[str], env: dict[str, str]) -> str:
        """Note the prompt and end well."""
        seen.append(command[2])
        return json.dumps(RESULT)

    context = PrContext(project, github, frozenset(), frozenset({BOT}))
    return run_step(step, 7, context, ClaudeRun(claude), commands=False)


def _record(step: str) -> str:
    """A run record at commit c1 that ended well."""
    return (
        f"<!-- harness-run v1 project=example role=engineer step={step} round=1 "
        "outcome=ok head=c1 -->"
    )


def test_the_fix_step_records_the_findings_it_answers(project: Project) -> None:
    """The record holds the waiting findings, and the review after it reads them."""
    github = FakeGitHub(head_sha="c1")
    waiting = finding("R2", "accepted", blocking=False)
    save_ledger(github, pr=7, ledger=Ledger((waiting,)), project=project.id)
    _run("fix", project, github, [])
    [record] = read_run_records(github.stored, project=project.id, trusted=frozenset({BOT}))
    assert record.fields["answered"] == "R2"


def test_the_review_after_a_small_fix_gets_the_scoped_notice(project: Project) -> None:
    """Through the step runner, not only through the function that words the prompt."""
    github = FakeGitHub(head_sha="c1")
    waiting = finding("R2", "accepted", blocking=False)
    save_ledger(github, pr=7, ledger=Ledger((waiting,)), project=project.id)
    for step in ("implement", "review"):
        github.post_as(BOT, _record(step))
    _run("fix", project, github, [])
    github.head_sha = "c2"
    seen: list[str] = []
    _run("review", project, github, seen)
    assert "Scoped check of the fix for R2, commits c1 to c2." in seen[0]
