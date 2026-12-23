"""What the independent review of the pipeline found, each as a test (spec 011)."""

from pathlib import Path

import pytest

from vidhi.core.context import PrContext
from vidhi.core.guard import decide
from vidhi.core.ledger import LedgerError
from vidhi.core.project import load_project
from vidhi.services.pipeline import accept
from vidhi.services.pipeline_run import claim

from .conftest import write_settings
from .fakes import BOT
from .test_pipeline import OWNER, Claude, Hub, ready, said, step

ROOT = Path(__file__).resolve().parent.parent
STEP_WORKFLOW = ROOT / ".github" / "workflows" / "step.yml"


@pytest.fixture
def hub() -> Hub:
    hub = Hub()
    hub.add_issue(1)
    return hub


@pytest.fixture
def context(tmp_path: Path, hub: Hub) -> PrContext[Hub]:
    write_settings(tmp_path)
    project = load_project(tmp_path)
    return PrContext(project, hub, frozenset({OWNER}), frozenset({OWNER, BOT}))


@pytest.mark.spec011_AC4
def test_a_queued_label_alone_starts_nothing(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_labels(1, ["ai:queued"])
    claude = Claude()
    step(context, claude, [])
    assert claude.calls == []


@pytest.mark.spec011_AC4
def test_a_feature_no_approver_labelled_ready_starts_nothing(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.unapproved.add(1)
    hub.queued(1)
    claude = Claude()
    step(context, claude, [])
    assert claude.calls == []


@pytest.mark.spec011_AC4
@pytest.mark.parametrize("label", ["ready", "ai:queued", "ai:running", "ai:pipeline"])
def test_no_role_may_add_the_pipelines_labels(context: PrContext[Hub], label: str) -> None:
    command = f"gh issue edit 5 --add-label {label}"
    assert not decide("engineer", "Bash", {"command": command}, context.project).allowed


@pytest.mark.spec011_AC4
def test_accept_says_whether_it_queued_anything(hub: Hub, context: PrContext[Hub]) -> None:
    assert not accept(context, ready(login="stranger")).queued
    assert accept(context, ready()).queued


@pytest.mark.spec011_AC8
def test_a_stopped_feature_gives_its_pr_back_to_the_automatic_review(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.queued(1)
    hub.add_pr(2, 1)
    step(context, Claude(), [])
    assert "ai:pipeline" not in hub.labels(2)


@pytest.mark.spec011_AC9
def test_a_claim_error_says_why_and_starts_the_next(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_issue(3)
    hub.queued(1)
    hub.queued(3)
    hub.add_pr(2, 1)
    hub.create_comment(2, "<!-- harness-ledger v1 project=example -->\n```json\nbroken\n```")
    sent: list[tuple[int, int]] = []
    with pytest.raises(LedgerError):
        step(context, Claude(), sent)
    assert "could not" in said(hub, 2) + said(hub, 1)
    assert sent == [(0, 0)]


@pytest.mark.spec011_AC9
def test_the_taken_feature_is_reported_even_when_the_claim_fails(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.queued(1)
    hub.add_pr(2, 1)
    hub.create_comment(2, "<!-- harness-ledger v1 project=example -->\n```json\nbroken\n```")
    taken: list[int] = []
    with pytest.raises(LedgerError):
        claim(context, 0, hops=0, dispatch=lambda f, h: None, on_taken=taken.append)
    assert taken == [1]


@pytest.mark.spec011_AC10
@pytest.mark.parametrize("text", ["You've hit your weekly limit", "You've hit your session limit"])
def test_the_limit_messages_halt(hub: Hub, context: PrContext[Hub], text: str) -> None:
    accept(context, ready())
    step(context, Claude(subtype="error_during_execution", text=text), [])
    assert "ai:pipeline-halted" in hub.labels(1)


@pytest.mark.spec011_AC13
def test_switching_off_says_so_on_the_running_feature(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_labels(1, ["ai:running"])
    claim(context, 1, hops=0, dispatch=lambda f, h: None, enabled=False)
    assert "off" in said(hub, 1)
    assert "ai:needs-human" in hub.labels(1)


@pytest.mark.spec011_AC9
def test_a_run_that_dies_before_claiming_is_still_cleaned_up() -> None:
    text = STEP_WORKFLOW.read_text(encoding="utf-8")
    assert "needs.run.outputs.feature || inputs.feature" in text
    assert "steps.claim.outputs.claimed" in text


@pytest.mark.spec011_AC4
def test_only_known_commands_from_an_accepted_event_start_a_run_job() -> None:
    text = STEP_WORKFLOW.read_text(encoding="utf-8")
    # A comment run starts a named run for the step, so no step runs in the comment's own run.
    assert "if: always() && github.event_name == 'workflow_dispatch'" in text
    assert "startsWith(github.event.comment.body, '/')" not in text
    assert "group: vidhi-pipeline-accept-" in text


@pytest.mark.spec011_AC5
def test_the_step_that_runs_claude_holds_no_dispatch_token() -> None:
    text = STEP_WORKFLOW.read_text(encoding="utf-8")
    running = text.split("- name: Run the step")[1].split("- name:")[0]
    assert "VIDHI_DISPATCH_TOKEN" not in running
    assert "harness-pipeline dispatch" in text
