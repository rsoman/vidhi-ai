"""The reusable review workflow and the caller a project copies (spec 004, ADR 0005).

Checked as text, like test_workflows.py: no YAML library is part of the stack, and each check
needs only a few exact lines. What the workflow decides and posts is tested in
test_review_on_github.py; here, that the workflow wires it up the way the ACs need.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
REVIEW = ROOT / ".github" / "workflows" / "review.yml"
CALLER = ROOT / "project-template" / ".github" / "workflows" / "vidhi-review.yml"


def _review() -> str:
    """The reusable workflow's text."""
    return REVIEW.read_text(encoding="utf-8")


def _caller() -> str:
    """The caller's text."""
    return CALLER.read_text(encoding="utf-8")


def _job(text: str, name: str) -> str:
    """One job's block: from `  <name>:` up to the next job at the same indent, or the end."""
    found = re.search(rf"(?ms)^  {re.escape(name)}:\n(.*?)(?=^  [a-z][a-z-]*:\n|\Z)", text)
    assert found, f"no job {name}"
    return found.group(1)


def _steps(job: str) -> list[str]:
    """A job's steps, each as its own block of text, in order."""
    return re.split(r"(?m)^      - ", job.split("    steps:\n", 1)[1])[1:]


@pytest.mark.spec004_AC1
def test_the_caller_starts_on_opened_ready_and_labeled_only() -> None:
    text = _caller()
    assert "pull_request_target:" in text
    assert "types: [opened, ready_for_review, labeled]" in text
    assert "synchronize" not in text
    assert "workflow_dispatch:" in text


@pytest.mark.spec004_AC3
def test_reviews_of_one_pr_queue_and_reviews_of_different_prs_do_not() -> None:
    job = _job(_review(), "review")
    assert "concurrency:" in job
    assert "group: vidhi-review-${{ github.repository }}-${{ inputs.pr }}" in job
    assert "cancel-in-progress: false" in job


@pytest.mark.spec004_AC5
def test_the_off_switch_is_one_repository_variable() -> None:
    assert "auto_review: ${{ vars.VIDHI_AUTO_REVIEW }}" in _caller()
    assert "VIDHI_AUTO_REVIEW: ${{ inputs.auto_review }}" in _job(_review(), "decide")


@pytest.mark.spec004_AC6
def test_the_project_is_checked_out_only_for_a_review_and_without_a_stored_token() -> None:
    text = _review()
    decide, note = _job(text, "decide"), _job(text, "fork-note")
    for job in (decide, note):
        # The one checkout is vidhi itself; the project (and a fork's code) is never fetched.
        assert job.count("uses: actions/checkout") == job.count("repository: rsoman/vidhi-ai") == 1
    review = _job(text, "review")
    assert "ref: refs/pull/${{ inputs.pr }}/head" in review
    assert "persist-credentials: false" in review
    assert "needs.decide.outputs.action == 'review'" in review
    assert "needs.decide.outputs.action == 'fork-note'" in note


@pytest.mark.spec004_AC8
def test_the_review_runs_through_the_harness_with_the_plugin_folder() -> None:
    text = _review()
    assert "claude-code-action" not in text
    review = _job(text, "review")
    assert 'harness-review run --pr "$PR_NUMBER"' in review
    assert "VIDHI_PLUGIN_DIR: ${{ runner.temp }}/vidhi" in review
    assert "npm install --global @anthropic-ai/claude-code" in review


@pytest.mark.spec004_AC9
def test_the_harness_is_checked_out_at_the_workflows_own_version_outside_the_project() -> None:
    text = _review()
    assert text.count("repository: rsoman/vidhi-ai") == 3
    assert text.count('mv vidhi-harness "$RUNNER_TEMP/vidhi"') == 3


@pytest.mark.spec004_AC10
@pytest.mark.spec004_AC11
def test_the_team_token_can_comment_but_not_push_or_change_files() -> None:
    review = _job(_review(), "review")
    assert "uses: actions/create-github-app-token@v3" in review
    assert "permission-contents: read" in review
    assert "permission-pull-requests: write" in review
    assert "permission-issues: read" in review
    assert "permission-workflows" not in review
    run = next(step for step in _steps(review) if "harness-review run" in step)
    assert "VIDHI_AGENT_TOKEN: ${{ steps.token.outputs.token }}" in run
    assert "VIDHI_AGENT_SLUG: ${{ steps.token.outputs.app-slug }}" in run
    # The workflow's own GITHUB_TOKEN never reaches the review: it would post as github-actions.
    assert "github.token" not in run
    assert "GITHUB_TOKEN" not in run


@pytest.mark.spec004_AC11
def test_the_caller_grants_only_reads() -> None:
    permissions = _caller().split("permissions:\n", 1)[1].split("\n\n", 1)[0]
    assert "write" not in permissions
    assert "contents: read" in permissions
    assert "pull-requests: read" in permissions


@pytest.mark.spec004_AC12
def test_the_review_has_a_time_limit_and_a_job_limit_above_it() -> None:
    review = _job(_review(), "review")
    minutes = int(re.search(r"VIDHI_STEP_TIMEOUT_MIN: \"(\d+)\"", review).group(1))  # type: ignore[union-attr]
    job_limit = int(re.search(r"timeout-minutes: (\d+)", review).group(1))  # type: ignore[union-attr]
    assert job_limit >= minutes + 10


@pytest.mark.spec004_AC14
def test_settings_are_checked_before_any_token_or_claude_work() -> None:
    for name in ("review", "fork-note"):
        steps = _steps(_job(_review(), name))
        settings = next(i for i, s in enumerate(steps) if "harness-review settings" in s)
        token = next(i for i, s in enumerate(steps) if "create-github-app-token" in s)
        assert settings < token, name
    text = _review()
    assert "CLAUDE_CODE_OAUTH_TOKEN:\n        required: false" in text
    assert "VIDHI_AGENT_KEY:\n        required: false" in text


@pytest.mark.spec004_AC15
def test_a_refused_app_token_fails_with_a_message_naming_github() -> None:
    for name in ("review", "fork-note"):
        steps = _steps(_job(_review(), name))
        token = next(s for s in steps if "create-github-app-token" in s)
        assert "continue-on-error: true" in token
        refused = next(s for s in steps if "steps.token.outcome == 'failure'" in s)
        assert "GitHub refused the agent App's access" in refused
        assert "exit 1" in refused


@pytest.mark.spec004_AC16
def test_the_caller_holds_no_review_logic() -> None:
    text = _caller()
    assert "uses: rsoman/vidhi-ai/.github/workflows/review.yml@v" in text
    assert "run:" not in text
    assert "claude" not in text.lower().replace("claude_code_oauth_token", "")
    assert "steps:" not in text
    assert "CLAUDE_CODE_OAUTH_TOKEN: ${{ secrets.CLAUDE_CODE_OAUTH_TOKEN }}" in text
    assert "VIDHI_AGENT_KEY: ${{ secrets.VIDHI_AGENT_KEY }}" in text
    assert "secrets: inherit" not in text


@pytest.mark.spec004_AC18
def test_transcripts_are_uploaded_only_for_private_repositories_for_90_days() -> None:
    review = _job(_review(), "review")
    upload = next(step for step in _steps(review) if "upload-artifact" in step)
    assert "github.event.repository.private" in upload
    assert "retention-days: 90" in upload
    run = next(step for step in _steps(review) if "harness-review run" in step)
    assert "VIDHI_REPO_PRIVATE: ${{ github.event.repository.private }}" in run
    assert "VIDHI_TRANSCRIPTS_DIR: ${{ runner.temp }}/vidhi-transcripts" in run


@pytest.mark.spec004_AC8
def test_the_review_is_told_the_default_branch_whose_settings_it_uses() -> None:
    review = _job(_review(), "review")
    run = next(step for step in _steps(review) if "harness-review run" in step)
    assert "VIDHI_DEFAULT_BRANCH: ${{ github.event.repository.default_branch }}" in run
    checkout = next(step for step in _steps(review) if "refs/pull/" in step)
    assert "fetch-depth: 0" in checkout


def test_values_reach_the_shell_only_through_env() -> None:
    """No `${{ }}` inside a run line: event text such as a branch name cannot become a command."""
    for text in (_review(), _caller()):
        in_run = False
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("run:"):
                in_run = True
                assert "${{" not in stripped
            elif in_run and line.startswith(" " * 12) and "${{" in line:
                pytest.fail(f"expression inside a run block: {line}")
            elif not line.startswith(" " * 12):
                in_run = False
