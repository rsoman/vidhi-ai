"""A /run-next comment carries on a stopped GitHub pipeline (spec 045)."""

import re
from dataclasses import replace
from pathlib import Path

import pytest

from tests.test_pipeline import OWNER, Claude, Hub, ready, said, step
from vidhi.core.context import PrContext
from vidhi.core.guard import decide
from vidhi.core.ledger import Finding, Ledger
from vidhi.core.pipeline import Trigger, is_gate_comment, read_trigger
from vidhi.core.project import load_project
from vidhi.services.owner_commands import load_ledger
from vidhi.services.pipeline import Accepted, accept

from .conftest import write_settings
from .fakes import BOT

ROOT = Path(__file__).resolve().parent.parent
STEP = ROOT / ".github" / "workflows" / "step.yml"
CALLER = ROOT / ".github" / "workflows" / "vidhi-pipeline.yml"
ASK = "/run-next\n1. yes\n2. the second one"
ROLES = ("product-owner", "designer", "engineer", "lead-engineer", "qa")


class SavingHub(Hub):
    """The in-memory GitHub, which can also change a comment, as saving the findings does."""

    def update_comment(self, comment_id: int, body: str) -> None:
        for comments in self.said.values():
            for index, comment in enumerate(comments):
                if comment.id == comment_id:
                    comments[index] = type(comment)(comment_id, body, comment.author)


@pytest.fixture
def hub() -> SavingHub:
    """A feature the pipeline started and then stopped."""
    hub = SavingHub()
    hub.add_issue(1, "ai:pipeline", "ai:needs-human")
    return hub


@pytest.fixture
def context(tmp_path: Path, hub: SavingHub) -> PrContext[Hub]:
    """The example project, with the owner as its only approver."""
    write_settings(tmp_path)
    project = load_project(tmp_path)
    return PrContext(project, hub, frozenset({OWNER}), frozenset({OWNER, BOT}))


def _record(step_name: str, head: str = "h1") -> str:
    """A finished run record."""
    return (
        f"<!-- harness-run v1 project=example role=engineer step={step_name} round=1 "
        f"head={head} outcome=ok -->"
    )


def _ask(
    context: PrContext[Hub],
    hub: Hub,
    number: int = 1,
    body: str = ASK,
    author: str = OWNER,
    *,
    enabled: bool = True,
) -> Accepted:
    """Write the comment and let the pipeline act on it."""
    hub.create_comment(number, body, author)
    trigger = Trigger("next", number, hub.comments(number)[-1], on_pr=number in hub.prs)
    return accept(context, trigger, enabled=enabled)


def _replies(hub: Hub, number: int, before: int) -> list[str]:
    """What the pipeline wrote after the owner's comment."""
    return [c.body for c in hub.comments(number)[before + 1 :]]


def _event(body: str, *, on_pr: bool) -> dict[str, object]:
    """A new comment as GitHub sends it."""
    issue: dict[str, object] = {"number": 4}
    if on_pr:
        issue["pull_request"] = {}
    return {
        "action": "created",
        "issue": issue,
        "comment": {"id": 9, "body": body, "user": {"login": OWNER}},
    }


@pytest.mark.spec045_AC1
@pytest.mark.spec045_AC2
@pytest.mark.parametrize("on_pr", [True, False])
def test_the_comment_is_read_on_an_issue_and_on_a_pr(on_pr: bool) -> None:
    trigger = read_trigger("issue_comment", _event(ASK, on_pr=on_pr))
    assert trigger is not None
    assert (trigger.kind, trigger.on_pr) == ("next", on_pr)


@pytest.mark.spec045_AC1
@pytest.mark.parametrize("body", ["please /run-next", "/run-nextnow", "yes", "1 yes\n/run-next"])
def test_only_a_first_line_that_starts_with_it_counts(body: str) -> None:
    assert read_trigger("issue_comment", _event(body, on_pr=False)) is None


@pytest.mark.spec045_AC1
def test_a_step_that_already_ran_may_run_again(context: PrContext[Hub], hub: Hub) -> None:
    hub.create_comment(1, _record("spec"))
    assert _ask(context, hub).queued
    claude = Claude()
    step(context, claude, [])
    assert claude.calls == ["/vidhi:spec 1"]


@pytest.mark.spec045_AC1
def test_on_a_pr_it_carries_on_the_feature(context: PrContext[Hub], hub: Hub) -> None:
    hub.add_pr(2, 1)
    hub.files = ["specs/001-x.md"]
    assert _ask(context, hub, 2).queued
    claude = Claude()
    step(context, claude, [])
    assert claude.calls == ["/vidhi:spec-review 2"]


@pytest.mark.spec045_AC2
def test_the_spec_step_reads_the_lines_as_answers() -> None:
    text = (ROOT / "skills" / "spec" / "SKILL.md").read_text(encoding="utf-8")
    assert "/run-next" in text


@pytest.mark.spec045_AC3
def test_a_stop_for_questions_says_to_answer_with_the_comment(
    context: PrContext[Hub], hub: Hub
) -> None:
    hub.remove_label(1, "ai:needs-human")
    accept(context, ready())

    class Asking(Claude):
        """A spec step that asks its questions and waits."""

        def __call__(self, command: list[str], env: dict[str, str]) -> str:
            hub.add_labels(1, ["ai:needs-human"])
            return super().__call__(command, env)

    step(context, Asking(), [])
    assert "comment that starts with `/run-next`" in said(hub, 1)


@pytest.mark.spec045_AC4
def test_an_earlier_block_takes_effect_before_the_next_step(
    context: PrContext[Hub], hub: Hub
) -> None:
    hub.add_pr(2, 1)
    hub.files = ["src/x.py"]
    finding = Finding.from_dict(
        {
            "id": "R5",
            "step": "review",
            "round": 1,
            "blocking": False,
            "confidence": "high",
            "rule": "r",
            "evidence": "e",
            "file": None,
            "line_start": None,
            "line_end": None,
        }
    )
    hub.create_comment(2, Ledger((finding,)).to_comment("example"))
    hub.create_comment(2, "block R5", OWNER)
    _ask(context, hub, 2, "/run-next")
    assert load_ledger(hub, context.project, 2).get("R5").blocking


@pytest.mark.spec045_AC5
def test_a_missing_approval_is_said_once_and_nothing_runs(
    context: PrContext[Hub], hub: Hub
) -> None:
    hub.add_pr(2, 1)
    hub.files = ["specs/001-x.md"]
    hub.create_comment(2, _record("spec-review"))
    before = len(hub.comments(2))
    assert not _ask(context, hub, 2).queued
    replies = _replies(hub, 2, before)
    assert len(replies) == 1 and "/approve-spec" in replies[0]
    assert "ai:queued" not in hub.labels(1)


@pytest.mark.spec045_AC6
@pytest.mark.parametrize("number", [1, 2])
def test_work_the_pipeline_did_not_start_is_left_alone(
    context: PrContext[Hub], hub: Hub, number: int
) -> None:
    hub.remove_label(1, "ai:pipeline")
    hub.add_pr(2, 1)
    before = len(hub.comments(number))
    assert not _ask(context, hub, number).queued
    replies = _replies(hub, number, before)
    assert len(replies) == 1 and "`ready`" in replies[0]


@pytest.mark.spec045_AC6
def test_a_pr_that_closes_no_issue_is_left_alone(context: PrContext[Hub], hub: Hub) -> None:
    hub.add_pr(2, 1)
    del hub.bodies[2]
    assert not _ask(context, hub, 2).queued
    assert "`ready`" in said(hub, 2)


@pytest.mark.spec045_AC7
@pytest.mark.parametrize(
    ("label", "words"), [("ai:running", "already running"), ("ai:queued", "already waiting")]
)
def test_a_repeat_adds_no_second_run(
    context: PrContext[Hub], hub: Hub, label: str, words: str
) -> None:
    hub.create_comment(1, "<!-- harness-pipeline v1 project=example state=queued -->")
    hub.add_labels(1, [label])
    before = len(hub.comments(1))
    _ask(context, hub)
    replies = _replies(hub, 1, before)
    assert len(replies) == 1 and words in replies[0]


@pytest.mark.spec045_AC8
@pytest.mark.parametrize(
    ("author", "body", "reason"),
    [
        ("stranger", ASK, "not an approver"),
        (BOT, ASK, "not an approver"),
        (OWNER, "/run-next\n\nGenerated with [Claude Code](https://claude.ai/code)", "Claude"),
    ],
)
def test_only_an_approvers_own_comment_counts(
    context: PrContext[Hub], hub: Hub, author: str, body: str, reason: str
) -> None:
    before = len(hub.comments(1))
    assert not _ask(context, hub, 1, body, author).queued
    replies = _replies(hub, 1, before)
    assert len(replies) == 1 and "ignored" in replies[0] and reason in replies[0]


@pytest.mark.spec045_AC8
@pytest.mark.parametrize("role", ROLES)
def test_no_role_can_post_the_command(context: PrContext[Hub], role: str) -> None:
    command = 'gh issue comment 1 --body "/run-next"'
    assert not decide(role, "Bash", {"command": command}, context.project).allowed


@pytest.mark.spec045_AC9
def test_with_the_pipeline_off_it_says_so(context: PrContext[Hub], hub: Hub) -> None:
    before = len(hub.comments(1))
    assert not _ask(context, hub, enabled=False).queued
    replies = _replies(hub, 1, before)
    assert len(replies) == 1 and "off" in replies[0]


@pytest.mark.spec045_AC10
def test_it_restarts_a_halted_pipeline(context: PrContext[Hub], hub: Hub) -> None:
    hub.add_labels(1, ["ai:pipeline-halted"])
    assert _ask(context, hub).queued
    assert "ai:pipeline-halted" not in hub.labels(1)


@pytest.mark.spec045_AC11
@pytest.mark.parametrize("body", ["/approve-spec", "/approve-plan", "/fix", "/revise-plan\nWhy?"])
def test_the_other_comments_start_work_as_before(body: str) -> None:
    trigger = read_trigger("issue_comment", _event(body, on_pr=True))
    assert is_gate_comment(body) and trigger is not None and trigger.kind == "gate"


def _job(name: str) -> str:
    """One job of step.yml, from its name to the next job."""
    text = STEP.read_text(encoding="utf-8")
    return re.split(r"\n  [a-z-]+:\n", text.split(f"\n  {name}:\n", 1)[1])[0]


@pytest.mark.spec045_AC2
@pytest.mark.spec045_AC9
def test_the_workflow_hears_the_comment_even_when_off() -> None:
    accept_job = _job("accept")
    assert "startsWith(github.event.comment.body, '/run-next')" in accept_job
    assert "inputs.pipeline == 'on' &&" in accept_job
    assert "VIDHI_PIPELINE: ${{ inputs.pipeline }}" in accept_job


@pytest.mark.spec045_AC12
def test_every_checkout_takes_vidhi_from_the_given_ref() -> None:
    text = STEP.read_text(encoding="utf-8")
    refs = re.findall(r"repository: rsoman/vidhi-ai\s+ref: (.+)", text)
    assert refs and set(refs) == {"${{ inputs.vidhi_ref }}"}
    assert re.search(r'vidhi_ref:\n(?:.*\n){1,4}?\s+default: "v\d+\.\d+\.\d+"', text)


@pytest.mark.spec045_AC12
def test_vidhi_ai_calls_the_pipeline_at_its_own_commit() -> None:
    text = CALLER.read_text(encoding="utf-8")
    assert "uses: ./.github/workflows/step.yml" in text
    assert "vidhi_ref: ${{ github.sha }}" in text
    assert "types: [labeled]" in text and "workflow_dispatch:" in text


@pytest.mark.spec045_AC5
def test_a_closed_pr_leaves_nothing_to_carry_on(context: PrContext[Hub], hub: Hub) -> None:
    hub.add_pr(2, 1)
    hub.prs[2] = replace(hub.prs[2], state="closed")
    assert not _ask(context, hub).queued
    assert "PR is closed" in said(hub, 1)


@pytest.mark.spec045_AC4
def test_a_findings_record_that_cannot_be_read_stops_before_any_step(
    context: PrContext[Hub], hub: Hub
) -> None:
    hub.add_pr(2, 1)
    hub.create_comment(2, "<!-- harness-ledger v1 project=example -->\n```json\nbroken\n```")
    accepted = _ask(context, hub)
    assert accepted.outcome.code == 1 and not accepted.queued
