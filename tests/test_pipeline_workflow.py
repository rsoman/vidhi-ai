"""step.yml, its caller and the review's skip (spec 011). Checked as text, like the other
workflow tests."""

from pathlib import Path

import pytest

from vidhi.core.github import PullRequest
from vidhi.services.review import decide

ROOT = Path(__file__).resolve().parent.parent
STEP = ROOT / ".github" / "workflows" / "step.yml"
CALLER = ROOT / "project-template" / ".github" / "workflows" / "vidhi-pipeline.yml"


@pytest.mark.spec011_AC15
def test_the_caller_holds_triggers_and_no_pipeline_logic() -> None:
    text = CALLER.read_text(encoding="utf-8")
    assert "uses: rsoman/vidhi-ai/.github/workflows/step.yml@v" in text
    assert "types: [labeled]" in text
    assert "issue_comment:" in text
    assert "workflow_dispatch:" in text
    assert "run:" not in text


@pytest.mark.spec011_AC13
@pytest.mark.spec011_AC14
def test_the_pipeline_runs_only_when_the_variable_says_on() -> None:
    assert "vars.VIDHI_PIPELINE" in CALLER.read_text(encoding="utf-8")
    assert "inputs.pipeline == 'on'" in STEP.read_text(encoding="utf-8")


@pytest.mark.spec011_AC7
def test_run_jobs_queue_and_none_is_dropped() -> None:
    text = STEP.read_text(encoding="utf-8")
    assert "group: vidhi-pipeline-${{ github.repository }}" in text
    assert "cancel-in-progress: false" in text
    assert "queue: max" in text


@pytest.mark.spec011_AC9
def test_a_dead_run_job_is_cleaned_up() -> None:
    assert "harness-pipeline abort" in STEP.read_text(encoding="utf-8")


@pytest.mark.spec011_AC8
def test_the_automatic_review_skips_a_pipeline_pr() -> None:
    pr = PullRequest(2, "h", ("ai:pipeline",), head_repo="a/b", base_repo="a/b")
    event = {"action": "ready_for_review"}
    auto = decide("pull_request_target", event, pr, repository="a/b", auto_review="")
    assert auto.action == "skip"
    by_hand = decide("workflow_dispatch", {}, pr, repository="a/b", auto_review="")
    assert by_hand.action == "review"
