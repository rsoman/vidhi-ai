"""A wrong Claude sign-in stops work on GitHub before any label or record changes."""

from pathlib import Path

import pytest

from vidhi.core.claude_sign_in import BOTH, MISSING
from vidhi.core.context import PrContext
from vidhi.core.project import load_project
from vidhi.services.ask_walkthrough import ask_walkthrough
from vidhi.services.pipeline import accept
from vidhi.services.pipeline_run import claim

from . import test_interview as talk
from . import test_onboarding_on_github as board
from . import test_walkthrough_optional as walk
from .test_pipeline import Hub, context, hub, ready, said

__all__ = ["context", "hub"]

SUBSCRIPTION = "CLAUDE_CODE_OAUTH_TOKEN"
KEY = "ANTHROPIC_API_KEY"


@pytest.fixture(params=["neither", "both"])
def wrong(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> str:
    """A GitHub run with a wrong sign-in, and the message it must get."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    if request.param == "neither":
        monkeypatch.delenv(SUBSCRIPTION)
        return MISSING
    monkeypatch.setenv(KEY, "set")
    return BOTH


def test_the_ready_label_queues_nothing(wrong: str, hub: Hub, context: PrContext[Hub]) -> None:
    accepted = accept(context, ready())
    assert not accepted.queued
    assert hub.labels(1) == ()
    assert wrong in said(hub, 1)


def test_a_claim_takes_no_feature(wrong: str, hub: Hub, context: PrContext[Hub]) -> None:
    hub.queued(1)
    before = hub.labels(1)
    taken = claim(context, 0, hops=0, dispatch=lambda feature, hops: None)
    assert not taken.feature
    assert hub.labels(1) == before
    assert wrong in said(hub, 1)


def test_a_key_alone_queues_as_a_token_does(
    hub: Hub, context: PrContext[Hub], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.delenv(SUBSCRIPTION)
    monkeypatch.setenv(KEY, "set")
    assert accept(context, ready()).queued


def test_a_walkthrough_is_not_started(wrong: str, example_repo: Path) -> None:
    hub = walk._hub()
    loaded = load_project(example_repo)
    asked = ask_walkthrough(walk._context(loaded, hub), 2, author=walk.OWNER, enabled=True)
    assert not asked.start
    assert wrong in hub.comments(2)[-1].body


def test_no_interview_run_starts(wrong: str, example_repo: Path) -> None:
    hub = talk.InterviewHub(events=talk._labeled())
    steps, _ = talk._serve(example_repo, hub)
    assert steps.runs == []
    assert wrong in hub.stored[-1].body


def test_no_onboarding_run_starts(wrong: str, example_repo: Path) -> None:
    hub = board.OnboardingHub(events=board._labeled())
    steps, _ = board._serve(example_repo, hub)
    assert steps.runs == []
    assert wrong in hub.stored[-1].body


def test_a_running_feature_frees_the_slot(wrong: str, hub: Hub, context: PrContext[Hub]) -> None:
    hub.queued(1)
    hub.add_labels(1, ["ai:running"])
    claim(context, 1, hops=1, dispatch=lambda feature, hops: None)
    assert "ai:running" not in hub.labels(1)
    assert "ai:needs-human" in hub.labels(1)
    assert wrong in said(hub, 1)
