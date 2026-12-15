"""The `harness-review` command as the review workflow runs it (spec 004): the event file in,
the action out to GITHUB_OUTPUT, and the run refused by harness-doctor's findings. GitHub is
FakeGitHub, put in place of the real client."""

import json
import sys
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub
from vidhi.adapters.claude_cli import run_claude_process
from vidhi.cli import review
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.services import review as review_service


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> FakeGitHub:
    """A FakeGitHub that every harness-review command uses instead of the real client."""
    fake = FakeGitHub()
    monkeypatch.setattr(review, "_client", lambda names: fake)  # pyright: ignore[reportUnknownLambdaType]
    return fake


def _main(monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    """Run `harness-review <args>` and return its exit code."""
    monkeypatch.setattr(sys, "argv", ["harness-review", *args])
    with pytest.raises(SystemExit) as stopped:
        review.main()
    return int(stopped.value.code or 0)


@pytest.mark.spec004_AC1
def test_decide_reads_the_event_and_hands_the_action_to_the_workflow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, github: FakeGitHub
) -> None:
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"action": "opened", "sender": {"type": "User"}}), "utf-8")
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(FakeGitHub, "repository", "acme/example", raising=False)
    assert _main(monkeypatch, "decide", "--pr", "7") == 0
    assert output.read_text("utf-8") == "action=review\n"


@pytest.mark.spec004_AC5
def test_decide_fails_on_a_switch_value_that_is_neither_on_nor_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, github: FakeGitHub
) -> None:
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"action": "opened"}), "utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request_target")
    monkeypatch.setenv("VIDHI_AUTO_REVIEW", "sometimes")
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    monkeypatch.setattr(FakeGitHub, "repository", "acme/example", raising=False)
    assert _main(monkeypatch, "decide", "--pr", "7") == 1


@pytest.mark.spec004_AC6
def test_fork_note_posts_as_the_app_once(
    monkeypatch: pytest.MonkeyPatch, github: FakeGitHub
) -> None:
    monkeypatch.setenv("VIDHI_AGENT_SLUG", BOT.removesuffix("[bot]"))
    assert _main(monkeypatch, "fork-note", "--pr", "7") == 0
    assert _main(monkeypatch, "fork-note", "--pr", "7") == 0
    assert len(github.stored) == 1


@pytest.mark.spec004_AC9
def test_run_is_refused_when_the_doctor_finds_a_problem(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch, github: FakeGitHub
) -> None:
    """The example project names no vidhi_version, which harness-doctor reports; the review is
    refused with that reason and Claude never starts."""
    monkeypatch.chdir(example_repo)
    monkeypatch.setenv("VIDHI_AGENT_SLUG", BOT.removesuffix("[bot]"))
    monkeypatch.setenv("VIDHI_DEFAULT_BRANCH", "main")
    monkeypatch.setattr(review, "use_default_branch_settings", lambda repo, ref: None)  # pyright: ignore[reportUnknownLambdaType]
    monkeypatch.setattr(
        review_service, "run_claude_process", lambda *a, **k: pytest.fail("Claude ran")
    )  # pyright: ignore[reportUnknownLambdaType]
    assert _main(monkeypatch, "run", "--pr", "7") == 1
    [note] = github.stored
    assert "vidhi_version" in note.body
    assert "did not start" in note.body


def test_a_command_that_needs_a_pr_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _main(monkeypatch, "run") == 2


@pytest.mark.spec004_AC12
def test_the_claude_process_is_stopped_at_its_time_limit() -> None:
    """A real process that runs too long is stopped; what it printed so far is kept."""
    command = [sys.executable, "-c", "import time; print('started', flush=True); time.sleep(30)"]
    output = run_claude_process(command, {}, timeout_s=1)
    assert output.timed_out
    assert "started" in output.stdout


def test_run_hands_the_approvers_over_under_the_projects_own_variable(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch, github: FakeGitHub
) -> None:
    """The workflow passes HARNESS_OWNER; a project whose settings name another variable still
    gets its approvers (spec 004 AC8: the same review as on the owner's computer)."""
    settings = example_repo / ".harness" / "project.toml"
    text = settings.read_text("utf-8").replace('"HARNESS_OWNER"', '"SHOP_OWNER"')
    settings.write_text(text, encoding="utf-8")
    monkeypatch.chdir(example_repo)
    monkeypatch.setenv("VIDHI_DEFAULT_BRANCH", "main")
    monkeypatch.setattr(review, "use_default_branch_settings", lambda repo, ref: None)  # pyright: ignore[reportUnknownLambdaType]
    monkeypatch.setenv("HARNESS_OWNER", "the-owner")
    monkeypatch.setenv("SHOP_OWNER", "")
    monkeypatch.delenv("SHOP_OWNER")
    seen: dict[str, object] = {}

    def capture(pr: int, context: PrContext[GitHub], run: object, **kwargs: object) -> Outcome:
        seen.update(kwargs, approvers=context.approvers)
        return Outcome()

    monkeypatch.setattr(review, "review_on_github", capture)
    assert _main(monkeypatch, "run", "--pr", "7") == 0
    assert seen["approvers"] == frozenset({"the-owner"})


@pytest.mark.spec004_AC8
def test_run_without_the_default_branch_name_does_not_start(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch, github: FakeGitHub
) -> None:
    monkeypatch.chdir(example_repo)
    monkeypatch.delenv("VIDHI_DEFAULT_BRANCH", raising=False)
    assert _main(monkeypatch, "run", "--pr", "7") == 1
    assert github.stored == []
