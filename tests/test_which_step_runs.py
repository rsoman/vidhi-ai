"""The owner sees which step runs: run names and one status comment on the issue and the PR."""

import json
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from tests.test_pipeline import OWNER, Claude, Hub, context, hub, ready, said, step
from vidhi.adapters.github_pipeline import PipelineClient
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHubError, Issue
from vidhi.core.pipeline import Trigger
from vidhi.core.run_record import read_run_records
from vidhi.core.status_comment import run_title_text
from vidhi.core.steps import STEP_NAMES, STEP_ROLES
from vidhi.services.pipeline import accept
from vidhi.services.pipeline_run import MAX_HOPS, abort, claim, run_claimed
from vidhi.services.run_start import next_title, start_run
from vidhi.services.run_step import ClaudeRun

from .fakes import BOT

__all__ = ["context", "hub"]

ROOT = Path(__file__).resolve().parent.parent
STEP_FILE = ROOT / ".github" / "workflows" / "step.yml"
CALLERS = (
    ROOT / ".github" / "workflows" / "vidhi-pipeline.yml",
    ROOT / "project-template" / ".github" / "workflows" / "vidhi-pipeline.yml",
)
RUN_URL = "https://github.com/acme/example/actions/runs/9"


def nothing(_feature: int, _hops: int) -> None:
    """A dispatch that starts nothing."""


def statuses(hub: Hub, number: int) -> list[str]:
    """The status comments on an issue or PR."""
    return [c.body for c in hub.comments(number) if "harness-status v1" in c.body]


def status(hub: Hub, number: int) -> str:
    """The one status comment there."""
    found = statuses(hub, number)
    assert len(found) == 1, found
    return found[0]


def record(hub: Hub, number: int, step_name: str) -> None:
    """A finished run of a step, as the harness records it."""
    fields = f"project=example role=x step={step_name} round=1 outcome=ok head=h1"
    if step_name == "bug-check":
        fields += " freeze=h1"
    if step_name == "implement":
        # The code was written from an older commit, so it is not written again.
        fields = fields.replace("head=h1", "head=h0")
    hub.create_comment(number, f"<!-- harness-run v1 {fields} -->", BOT)


def reviewing(hub: Hub) -> None:
    """A queued bug whose PR has code that waits for its review."""
    hub.queued(1)
    hub.add_labels(1, ["bug"])
    hub.add_pr(2, 1)
    for done in ("bug-repro", "bug-check", "implement"):
        record(hub, 2, done)


@pytest.mark.spec057_AC9
def test_every_step_has_a_plain_name() -> None:
    assert set(STEP_NAMES) >= set(STEP_ROLES)
    assert not set(STEP_NAMES.values()) & set(STEP_ROLES) - {"spec"}


@pytest.mark.spec057_AC1
def test_a_run_is_named_after_the_issue_the_step_and_the_round() -> None:
    assert run_title_text(174, "qa", 1) == "#174: QA"
    assert run_title_text(174, "qa", 2) == "#174: QA, round 2"


@pytest.mark.spec057_AC1
def test_the_next_run_is_named_before_it_starts(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)
    assert next_title(context, 0) == "#1: Review the code"
    record(hub, 2, "review")
    hub.prs[2] = replace(hub.prs[2], head_sha="h9")
    assert next_title(context, 0) == "#1: Review the code, round 2"


@pytest.mark.spec057_AC1
def test_a_run_whose_name_is_out_of_date_does_nothing_and_starts_another(
    hub: Hub, context: PrContext[Hub]
) -> None:
    reviewing(hub)
    sent: list[tuple[int, int]] = []

    def dispatch(feature: int, hops: int) -> None:
        sent.append((feature, hops))

    taken = claim(context, 0, hops=3, dispatch=dispatch, title="#1: QA")
    assert not taken.feature
    assert sent == [(0, 4)]
    assert "ai:queued" in hub.labels(1)
    assert "ai:running" not in hub.labels(1)
    again = claim(context, 0, hops=4, dispatch=dispatch, title="#1: Review the code")
    assert again.step == "review"


@pytest.mark.spec057_AC1
def test_a_name_that_stays_out_of_date_stops_at_the_run_limit(
    hub: Hub, context: PrContext[Hub]
) -> None:
    reviewing(hub)
    sent: list[tuple[int, int]] = []
    claim(context, 0, hops=MAX_HOPS, dispatch=lambda f, h: sent.append((f, h)), title="#1: QA")
    assert sent == []
    assert "runs in a row" in said(hub, 2)


@pytest.mark.spec057_AC1
def test_the_run_is_started_with_its_name(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)
    asked: list[dict[str, str]] = []
    start_run(context, 0, 0, asked.append)
    assert asked == [{"feature": "0", "hops": "0", "title": "#1: Review the code"}]


@pytest.mark.spec057_AC1
def test_an_older_pipeline_file_is_started_without_the_name(
    hub: Hub, context: PrContext[Hub]
) -> None:
    reviewing(hub)
    asked: list[dict[str, object]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        inputs = json.loads(request.content)["inputs"]
        if "title" in inputs:
            return httpx.Response(422, json={"message": 'Unexpected inputs provided: ["title"]'})
        asked.append(inputs)
        return httpx.Response(204)

    client = PipelineClient(
        token="t", repository="acme/example", transport=httpx.MockTransport(answer)
    )
    start_run(context, 0, 0, lambda i: client.dispatch("p.yml", ref="main", inputs=i))
    assert asked == [{"feature": "0", "hops": "0"}]


@pytest.mark.spec057_AC8
def test_a_refused_start_is_told_to_the_owner(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)

    def send(_inputs: dict[str, str]) -> None:
        raise GitHubError("Resource not accessible", status=403)

    start_run(context, 0, 0, send)
    assert "could not start the next run: Resource not accessible" in said(hub, 2)


@pytest.mark.spec057_AC2
def test_a_run_that_reads_a_comment_or_label_is_named_so() -> None:
    for caller in CALLERS:
        text = caller.read_text(encoding="utf-8")
        assert "run-name:" in text
        assert "inputs.title" in text
        assert "reading a comment" in text
        assert "reading a label" in text
        assert "title: ${{ inputs.title || '' }}" in text


@pytest.mark.spec057_AC2
def test_only_a_started_run_does_a_step() -> None:
    text = STEP_FILE.read_text(encoding="utf-8")
    run_job = text.split("\n  run:\n")[1].split("\n  cleanup:\n")[0]
    assert "if: always() && github.event_name == 'workflow_dispatch'\n" in run_job
    assert '--title "$TITLE"' in run_job
    accept_job = text.split("\n  run:\n")[0]
    assert "VIDHI_DISPATCH_TOKEN: ${{ github.token }}" in accept_job


@pytest.mark.spec057_AC3
@pytest.mark.spec057_AC5
def test_a_stop_is_shown_on_the_issue_and_the_pr_with_a_link(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.queued(1)
    hub.add_pr(2, 1)
    step(context, Claude(), [])
    shown = status(hub, 2)
    assert status(hub, 1) == shown
    message = next(c for c in hub.comments(2) if "What you do now" in c.body and c.body != shown)
    assert shown.startswith("Your turn.")
    assert f"https://github.com/acme/example/issues/2#issuecomment-{message.id}" in shown


@pytest.mark.spec057_AC3
def test_the_status_is_changed_in_place(hub: Hub, context: PrContext[Hub]) -> None:
    accept(context, ready())
    step(context, Claude(), [])
    accept(context, ready())
    step(context, Claude(), [])
    assert len(statuses(hub, 1)) == 1


@pytest.mark.spec057_AC3
def test_a_copy_by_someone_else_is_left_alone(hub: Hub, context: PrContext[Hub]) -> None:
    copied = "mine <!-- harness-status v1 project=example -->"
    hub.create_comment(1, copied, "stranger")
    accept(context, ready())
    assert copied in said(hub, 1)
    assert len(statuses(hub, 1)) == 2


@pytest.mark.spec057_AC4
def test_a_running_step_shows_its_run_and_what_follows(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)
    claim(context, 0, hops=0, dispatch=nothing, run_url=RUN_URL)
    shown = status(hub, 2)
    assert "Now: Review the code" in shown
    assert f"({RUN_URL})" in shown
    assert "Next: QA" in shown


@pytest.mark.spec057_AC6
def test_a_waiting_feature_names_the_one_it_waits_behind(hub: Hub, context: PrContext[Hub]) -> None:
    for number in (1, 3, 5):
        if number != 1:
            hub.add_issue(number)
        accept(context, ready(number))
    claim(context, 0, hops=0, dispatch=nothing)
    assert "Waiting behind #1." in status(hub, 3)
    assert "Waiting behind #1." in status(hub, 5)
    hub.remove_label(1, "ai:running")
    claim(context, 0, hops=0, dispatch=nothing)
    assert "Waiting behind #3." in status(hub, 5)


@pytest.mark.spec057_AC7
def test_a_dead_run_is_shown_as_stopped(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)
    claim(context, 0, hops=0, dispatch=nothing)
    abort(context, 1, dispatch=nothing)
    shown = status(hub, 2)
    assert shown.startswith("Your turn.")
    assert "Now:" not in shown


@pytest.mark.spec057_AC7
def test_switching_the_pipeline_off_shows_stopped(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)
    claim(context, 0, hops=0, dispatch=nothing)
    claim(context, 1, hops=0, dispatch=nothing, enabled=False)
    assert status(hub, 2).startswith("Your turn.")


@pytest.mark.spec057_AC8
@pytest.mark.parametrize("broken", ["create", "update"])
def test_a_status_that_cannot_be_written_stops_no_step(
    hub: Hub, context: PrContext[Hub], broken: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub.queued(1)
    create = hub.create_comment

    def refuse_create(pr: int, body: str, author: str = BOT) -> int:
        if "harness-status" in body:
            raise GitHubError("refused")
        return create(pr, body, author)

    def refuse_update(comment_id: int, body: str) -> None:
        raise GitHubError("refused")

    if broken == "create":
        monkeypatch.setattr(hub, "create_comment", refuse_create)
    else:
        hub.create_comment(1, "old <!-- harness-status v1 project=example -->", BOT)
        monkeypatch.setattr(hub, "update_comment", refuse_update)
    taken = claim(context, 0, hops=0, dispatch=nothing)
    assert taken.step == "spec"
    lines = [line.text for line in taken.outcome.lines]
    assert "The status comment could not be written: refused" in lines
    claude = Claude()
    run_claimed(context, ClaudeRun(claude), taken, dispatch=nothing)
    assert claude.calls == ["/vidhi:spec 1"]


@pytest.mark.spec057_AC9
def test_the_run_record_uses_the_plain_name_and_keeps_the_short_form(
    hub: Hub, context: PrContext[Hub]
) -> None:
    accept(context, ready())
    step(context, Claude(), [])
    body = next(c.body for c in hub.comments(1) if c.body.startswith("Run record:"))
    assert body.startswith("Run record: Write the spec, round 1 by product-owner")
    found = read_run_records(hub.comments(1), project="example", trusted=context.trusted)
    assert [r.fields["step"] for r in found] == ["spec"]


@pytest.mark.spec057_AC5
def test_a_gate_comment_by_the_owner_shows_the_wait_in_line(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_labels(1, ["ai:pipeline"])
    hub.add_pr(2, 1)
    hub.create_comment(2, "/approve-spec", OWNER)
    accept(context, Trigger("gate", 2, hub.comments(2)[0]))
    assert "Waiting for its turn." in status(hub, 2)


@pytest.mark.spec057_AC8
def test_a_refused_start_frees_a_running_feature(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)
    claim(context, 0, hops=0, dispatch=nothing)

    def send(_inputs: dict[str, str]) -> None:
        raise GitHubError("Resource not accessible", status=403)

    start_run(context, 1, 1, send)
    assert "ai:running" not in hub.labels(1)
    assert "ai:needs-human" in hub.labels(1)
    accept(context, Trigger("next", 2, Comment(9, "/run-next", OWNER), on_pr=True))
    assert "ai:queued" in hub.labels(1)


@pytest.mark.spec057_AC7
def test_the_clean_up_says_why_a_run_did_not_start(hub: Hub, context: PrContext[Hub]) -> None:
    reviewing(hub)
    abort(context, 1, dispatch=nothing, why="GitHub answered 403")
    assert "could not start the next run: GitHub answered 403" in said(hub, 2)
    assert status(hub, 2).startswith("Your turn.")


@pytest.mark.spec057_AC1
def test_nothing_is_named_while_a_feature_runs_or_all_are_halted(
    hub: Hub, context: PrContext[Hub]
) -> None:
    reviewing(hub)
    hub.add_issue(3, "ai:running")
    assert next_title(context, 0) == ""
    hub.remove_label(3, "ai:running")
    hub.add_labels(3, ["ai:pipeline-halted"])
    assert next_title(context, 0) == ""


@pytest.mark.spec057_AC1
def test_naming_a_run_changes_nothing(hub: Hub, context: PrContext[Hub]) -> None:
    hub.queued(1)
    hub.add_labels(1, ["bug", "ai:needs-spec"])
    record(hub, 1, "bug")
    before = (hub.labels(1), said(hub, 1))
    assert next_title(context, 0) == "#1: Triage the bug, round 2"
    assert (hub.labels(1), said(hub, 1)) == before
    assert claim(context, 0, hops=0, dispatch=nothing, title="#1: Triage the bug, round 2").step


@pytest.mark.spec057_AC8
def test_waiting_features_that_cannot_be_read_stop_no_step(
    hub: Hub, context: PrContext[Hub], monkeypatch: pytest.MonkeyPatch
) -> None:
    hub.queued(1)
    listed = hub.labeled_issues
    taken: list[int] = []

    def labeled(label: str, state: str = "open") -> list[Issue]:
        if label == "ai:queued" and taken:
            raise GitHubError("GitHub answered 502")
        return listed(label, state)

    monkeypatch.setattr(hub, "labeled_issues", labeled)
    assert claim(context, 0, hops=0, dispatch=nothing, on_taken=taken.append).step == "spec"


@pytest.mark.spec057_AC3
def test_an_owners_comment_that_quotes_the_status_is_left_alone(
    hub: Hub, context: PrContext[Hub]
) -> None:
    quoted = "why does it say this? <!-- harness-status v1 project=example -->"
    hub.create_comment(1, quoted, OWNER)
    accept(context, ready())
    assert quoted in said(hub, 1)


@pytest.mark.spec057_AC7
def test_a_feature_closed_between_steps_is_shown_as_stopped(
    hub: Hub, context: PrContext[Hub]
) -> None:
    reviewing(hub)
    claim(context, 0, hops=0, dispatch=nothing)
    hub.issues[1] = replace(hub.issues[1], state="closed")
    claim(context, 1, hops=1, dispatch=nothing)
    assert status(hub, 1).startswith("Your turn.")
