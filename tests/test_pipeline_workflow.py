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


GUARD_CALLER = ROOT / "project-template" / ".github" / "workflows" / "vidhi-test-guard.yml"


def _job(name: str) -> str:
    """The text of one job in step.yml: from its name to the next job's name."""
    text = STEP.read_text(encoding="utf-8")
    start = text.index(f"\n  {name}:\n")
    rest = text[start + 1 :]
    following = [
        rest.find(f"\n  {other}:\n")
        for other in ("accept", "run", "cleanup", "rerun-guard", "interview")
    ]
    ends = [index for index in following if index > 0]
    return rest[: min(ends)] if ends else rest


@pytest.mark.spec024_AC1
@pytest.mark.spec024_AC2
def test_the_pipeline_reruns_the_guard_on_an_allow_comment() -> None:
    job = _job("rerun-guard")
    assert "github.event_name == 'issue_comment'" in job
    assert "github.event.issue.pull_request" in job
    assert "startsWith(github.event.comment.body, '/allow-test-change')" in job
    assert "startsWith(github.event.comment.body, '/allow-protected-change')" in job
    assert "harness-test-guard rerun" in job
    # The re-run is asked with the workflow's own token, which may re-run a workflow.
    assert "${{ github.token }}" in job


@pytest.mark.spec024_AC5
def test_only_a_new_comment_reruns_the_guard() -> None:
    assert "github.event.action == 'created'" in _job("rerun-guard")


@pytest.mark.spec024_AC7
def test_the_rerun_ignores_the_pipeline_switch() -> None:
    job = _job("rerun-guard")
    assert "inputs.pipeline" not in job
    assert "needs:" not in job


@pytest.mark.spec024_AC4
def test_two_quick_comments_ask_for_one_rerun_and_no_pr_code_runs() -> None:
    job = _job("rerun-guard")
    assert (
        "group: vidhi-rerun-guard-${{ github.repository }}-${{ github.event.issue.number }}" in job
    )
    assert "cancel-in-progress: true" in job
    # Only vidhi itself and the default branch are checked out, never the PR's head.
    assert "pull_request.head" not in job
    assert "refs/pull" not in job


@pytest.mark.spec024_AC8
@pytest.mark.spec024_AC9
def test_the_projects_caller_files_need_no_change() -> None:
    caller = CALLER.read_text(encoding="utf-8")
    guard = GUARD_CALLER.read_text(encoding="utf-8")
    assert "issue_comment:\n    types: [created]" in caller
    assert "actions: write" in caller
    assert "types: [opened, synchronize, reopened, labeled]" in guard
    assert "issue_comment" not in guard
    assert "write" not in guard.split("permissions:", 1)[1].split("jobs:", 1)[0]


@pytest.mark.spec024_AC9
def test_the_other_pipeline_jobs_are_unchanged() -> None:
    assert "inputs.pipeline == 'on'" in _job("accept")
    assert "needs: accept" in _job("run")
    assert "needs: run" in _job("cleanup")
    assert "rerun" not in _job("accept") + _job("run") + _job("cleanup")


@pytest.mark.spec056_AC9
def test_the_pipeline_takes_the_comment_that_allows_a_test_change() -> None:
    accept = STEP.read_text(encoding="utf-8").split("\n  run:\n")[0]
    assert "startsWith(github.event.comment.body, '/allow-test-change')" in accept
