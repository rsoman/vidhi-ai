"""The pipeline against an in-memory GitHub and a stand-in for Claude (spec 011)."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from vidhi.adapters.claude_cli import ClaudeOutput
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, Issue, LabelEvent, PullRequest
from vidhi.core.ledger import LedgerError
from vidhi.core.pipeline import Trigger
from vidhi.core.project import load_project
from vidhi.services.pipeline import accept
from vidhi.services.pipeline_run import Claim, abort, claim, run_claimed
from vidhi.services.run_step import ClaudeRun

from .conftest import write_settings
from .fakes import BOT

OWNER = "owner"


@dataclass
class Hub:
    """Several issues and PRs with their comments and labels, in memory."""

    issues: dict[int, Issue] = field(default_factory=dict[int, Issue])
    prs: dict[int, PullRequest] = field(default_factory=dict[int, PullRequest])
    bodies: dict[int, str] = field(default_factory=dict[int, str])
    said: dict[int, list[Comment]] = field(default_factory=dict[int, list[Comment]])
    files: list[str] = field(default_factory=list[str])
    contents: dict[str, str] = field(default_factory=dict[str, str])
    next_id: int = 100
    # Issues no approver ever labelled ready.
    unapproved: set[int] = field(default_factory=set[int])
    # The merged PRs of each commit of the default branch.
    merged: dict[str, list[int]] = field(default_factory=dict[str, list[int]])

    def merged_pulls(self, sha: str) -> list[int]:
        return self.merged.get(sha, [])

    def queued(self, number: int) -> None:
        """Put a feature in the queue as accept does: the labels and the harness's marker."""
        self.add_labels(number, ["ai:pipeline", "ai:queued"])
        self.create_comment(number, "<!-- harness-pipeline v1 project=example state=queued -->")

    def add_issue(self, number: int, *labels: str) -> None:
        self.issues[number] = Issue(number, labels, "open")

    def title_issue(self, number: int, title: str) -> None:
        """Give an issue its title."""
        self.issues[number] = replace(self.issues[number], title=title)

    def ticket_title(self, number: int) -> str:
        """The title of an issue or PR."""
        found = self.issues.get(number)
        return found.title if found else ""

    def add_pr(self, number: int, issue: int) -> None:
        self.prs[number] = PullRequest(
            number,
            "h1",
            (),
            base_sha="base0",
            head_repo="acme/example",
            base_repo="acme/example",
            head_ref="b",
        )
        self.bodies[number] = f"Closes #{issue}"

    def labels(self, number: int) -> tuple[str, ...]:
        found = self.prs.get(number) or self.issues[number]
        return found.labels

    def comments(self, pr: int) -> list[Comment]:
        return list(self.said.get(pr, []))

    def list_comments(self, pr: int) -> list[tuple[int, str]]:
        return [(c.id, c.body) for c in self.comments(pr)]

    def create_comment(self, pr: int, body: str, author: str = BOT) -> int:
        self.next_id += 1
        self.said.setdefault(pr, []).append(Comment(self.next_id, body, author))
        return self.next_id

    def update_comment(self, comment_id: int, body: str) -> None:
        for number, comments in self.said.items():
            self.said[number] = [
                replace(c, body=body) if c.id == comment_id else c for c in comments
            ]

    def add_labels(self, pr: int, labels: list[str]) -> None:
        self._relabel(pr, lambda old: (*old, *(n for n in labels if n not in old)))

    def remove_label(self, pr: int, label: str) -> None:
        self._relabel(pr, lambda old: tuple(n for n in old if n != label))

    def _relabel(self, number: int, change: Callable[[tuple[str, ...]], tuple[str, ...]]) -> None:
        if number in self.prs:
            pr = self.prs[number]
            self.prs[number] = replace(pr, labels=change(pr.labels))
        else:
            issue = self.issues[number]
            self.issues[number] = replace(issue, labels=change(issue.labels))

    def label_events(self, pr: int) -> list[LabelEvent]:
        if pr in self.issues and pr not in self.unapproved:
            return [LabelEvent("labeled", "ready", OWNER)]
        return []

    def pull_request(self, pr: int) -> PullRequest:
        return self.prs[pr]

    def issue(self, number: int) -> Issue:
        return self.issues[number]

    def labeled_issues(self, label: str, state: str = "open") -> list[Issue]:
        return [i for i in self.issues.values() if label in i.labels and i.state == state]

    def create_issue(self, title: str, body: str, labels: list[str]) -> int:
        number = max((*self.issues, *self.prs, 90)) + 1
        self.issues[number] = Issue(number, tuple(labels), "open", title, body)
        return number

    def pulls_closing(self, issue: int) -> list[PullRequest]:
        return [p for n, p in self.prs.items() if self.bodies[n] == f"Closes #{issue}"]

    def issue_closed_by(self, pr: int) -> int | None:
        return int(self.bodies[pr].split("#")[1]) if pr in self.bodies else None

    def issues_closed(self, pr: int) -> tuple[int, ...]:
        """The one issue a PR closes."""
        closed = self.issue_closed_by(pr)
        return (closed,) if closed else ()

    def changed_files(self, pr: int) -> list[str]:
        return self.files

    def merge_base(self, base: str, head: str) -> str:
        return base

    def file_text(self, path: str, ref: str) -> str | None:
        if ref == "base0":
            return self.contents.get(f"{ref}:{path}")
        return self.contents.get(f"{ref}:{path}", self.contents.get(path))

    def folder_files(self, folder: str, ref: str) -> list[str]:
        return [path for path in self.contents if path.startswith(folder)]

    def commit_files(self, branch: str, parent: str, files: dict[str, str], message: str) -> str:
        self.contents.update(files)
        return "h2"

    def convert_to_draft(self, pr: int) -> None:
        """Turn the ready PR back into a draft."""

    def mark_ready(self, pr: int) -> None:
        return None

    def create_status(self, sha: str, *, state: str, context: str, description: str) -> None:
        return None

    def viewer_login(self) -> str:
        return BOT


@dataclass
class Claude:
    """A stand-in for Claude that answers with one result message."""

    subtype: str = "success"
    text: str = "done"
    calls: list[str] = field(default_factory=list[str])
    last: ClaudeOutput | None = None

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        self.calls.append(command[2])
        result: dict[str, object] = {"type": "result", "subtype": self.subtype, "result": self.text}
        if self.subtype != "success":
            result["is_error"] = True
        self.last = ClaudeOutput(json.dumps(result))
        return self.last.stdout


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


def ready(number: int = 1, login: str = OWNER) -> Trigger:
    return Trigger("ready", number, Comment(0, "", login))


def said(hub: Hub, number: int) -> str:
    return "\n".join(c.body for c in hub.comments(number))


def step(
    context: PrContext[Hub], claude: Claude, sent: list[tuple[int, int]], feature: int = 0
) -> Claim:
    """One run job: claim, then run the claimed step, as step.yml does."""

    def dispatch(number: int, hops: int) -> None:
        sent.append((number, hops))

    taken = claim(context, feature, hops=0, dispatch=dispatch)
    if taken.feature:
        run_claimed(context, ClaudeRun(claude), taken, dispatch=dispatch)
    return taken


@pytest.mark.spec011_AC1
def test_an_approvers_ready_label_queues_and_starts_the_spec_step(
    hub: Hub, context: PrContext[Hub]
) -> None:
    accept(context, ready())
    claude, sent = Claude(), []
    step(context, claude, sent)
    assert claude.calls == ["/vidhi:spec 1"]


@pytest.mark.spec011_AC1
def test_a_bug_starts_the_bug_step(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_labels(1, ["bug"])
    accept(context, ready())
    claude = Claude()
    step(context, claude, [])
    assert claude.calls == ["/vidhi:bug 1"]


@pytest.mark.spec059_AC8
def test_ready_on_an_issue_still_in_its_interview_queues_nothing(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_labels(1, ["interview"])
    accept(context, ready())
    assert "ai:queued" not in hub.labels(1)


@pytest.mark.spec011_AC4
def test_a_label_from_someone_else_is_noted_and_starts_nothing(
    hub: Hub, context: PrContext[Hub]
) -> None:
    accept(context, ready(login="stranger"))
    assert "ai:queued" not in hub.labels(1)
    assert "stranger" in said(hub, 1)


@pytest.mark.spec011_AC4
def test_a_gate_comment_posted_by_claude_starts_nothing(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_labels(1, ["ai:pipeline"])
    hub.add_pr(2, 1)
    comment = Comment(5, "/approve-spec\nGenerated with [Claude Code](x)", OWNER)
    accept(context, Trigger("gate", 2, comment))
    assert "ai:queued" not in hub.labels(1)


@pytest.mark.spec011_AC2
def test_approving_the_acs_queues_the_feature_and_runs_the_tests(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_labels(1, ["ai:pipeline"])
    hub.add_pr(2, 1)
    hub.create_comment(2, "/approve-spec", OWNER)
    for done in ("plan", "plan-challenge"):
        record = f"project=example role=engineer step={done} round=1 outcome=ok"
        hub.create_comment(2, f"<!-- harness-run v1 {record} -->", BOT)
    hub.create_comment(2, "/approve-plan", OWNER)
    accept(context, Trigger("gate", 2, hub.comments(2)[0]))
    marked: list[bool] = []

    class Watches(Claude):
        def __call__(self, command: list[str], env: dict[str, str]) -> str:
            marked.append("ai:pipeline" in hub.labels(2))
            return super().__call__(command, env)

    claude = Watches()
    step(context, claude, [])
    assert claude.calls == ["/vidhi:tests 2"]
    assert marked == [True]


@pytest.mark.spec011_AC6
def test_at_a_gate_one_comment_says_what_to_do_and_the_slot_is_freed(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.queued(1)
    hub.add_pr(2, 1)
    claude = Claude()
    step(context, claude, [])
    assert claude.calls == []
    assert said(hub, 2).count("/approve-spec") == 1
    assert "ai:running" not in hub.labels(1)


@pytest.mark.spec011_AC7
def test_a_second_feature_waits_and_is_told_behind_which(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_labels(1, ["ai:running"])
    hub.add_issue(3)
    accept(context, ready(3))
    assert "behind #1" in said(hub, 3)
    claude = Claude()
    step(context, claude, [])
    assert claude.calls == []


@pytest.mark.spec011_AC7
def test_queued_features_start_in_the_order_they_were_started(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_issue(3)
    accept(context, ready(3))
    accept(context, ready(1))
    claude = Claude()
    step(context, claude, [])
    assert claude.calls == ["/vidhi:spec 3"]


@pytest.mark.spec011_AC9
def test_a_failed_step_stops_the_feature_and_starts_the_next(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_issue(3)
    accept(context, ready(1))
    accept(context, ready(3))
    sent: list[tuple[int, int]] = []
    step(context, Claude(subtype="error_max_turns"), sent)
    assert "ai:needs-human" in hub.labels(1)
    assert "spec" in said(hub, 1)
    assert "ai:running" not in hub.labels(1)
    assert sent == [(0, 0)]


@pytest.mark.spec011_AC10
def test_a_reached_limit_halts_every_feature_until_the_owner_restarts(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_issue(3)
    accept(context, ready(1))
    accept(context, ready(3))
    sent: list[tuple[int, int]] = []
    step(context, Claude(subtype="error_during_execution", text="usage limit reached"), sent)
    assert "ai:pipeline-halted" in hub.labels(1)
    assert sent == []
    claude = Claude()
    step(context, claude, sent)
    assert claude.calls == []
    accept(context, ready(1))
    step(context, claude, sent)
    assert claude.calls


@pytest.mark.spec011_AC11
def test_a_closed_issue_runs_nothing(hub: Hub, context: PrContext[Hub]) -> None:
    accept(context, ready())
    hub.issues[1] = Issue(1, hub.labels(1), "closed")
    claude = Claude()
    step(context, claude, [])
    assert claude.calls == []


@pytest.mark.spec011_AC11
def test_a_feature_whose_pr_was_closed_is_dropped(hub: Hub, context: PrContext[Hub]) -> None:
    hub.queued(1)
    hub.add_pr(2, 1)
    hub.prs[2] = PullRequest(2, "h1", (), state="closed")
    step(context, Claude(), [])
    assert "ai:queued" not in hub.labels(1)


@pytest.mark.spec011_AC5
def test_a_pr_that_changes_the_harness_settings_is_not_run(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.queued(1)
    hub.add_pr(2, 1)
    hub.create_comment(2, "/approve-spec", OWNER)
    hub.files = [".claude/settings.json"]
    claude = Claude()
    step(context, claude, [])
    assert claude.calls == []
    assert "ai:needs-human" in hub.labels(1)


@pytest.mark.spec011_AC9
def test_a_dead_run_releases_its_feature(hub: Hub, context: PrContext[Hub]) -> None:
    hub.add_labels(1, ["ai:running"])
    abort(context, 1, dispatch=lambda f, h: None)
    assert "ai:running" not in hub.labels(1)
    assert "ai:needs-human" in hub.labels(1)


@pytest.mark.spec011_AC5
def test_a_continuation_only_advances_the_feature_it_names(
    hub: Hub, context: PrContext[Hub]
) -> None:
    hub.add_labels(1, ["ai:running"])
    claude = Claude()
    step(context, claude, [], feature=8)
    assert claude.calls == []


@pytest.mark.spec011_AC10
def test_words_in_the_transcript_do_not_halt_the_pipeline(
    hub: Hub, context: PrContext[Hub]
) -> None:
    accept(context, ready())

    class Reads(Claude):
        def __call__(self, command: list[str], env: dict[str, str]) -> str:
            super().__call__(command, env)
            assert self.last
            self.last = ClaudeOutput('{"type": "user", "text": "oauth token"}\n' + self.last.stdout)
            return self.last.stdout

    step(context, Reads(subtype="error_max_turns"), [])
    assert "ai:pipeline-halted" not in hub.labels(1)


@pytest.mark.spec011_AC9
def test_a_claim_that_fails_does_not_keep_the_slot(hub: Hub, context: PrContext[Hub]) -> None:
    hub.queued(1)
    hub.add_pr(2, 1)
    hub.create_comment(2, "<!-- harness-ledger v1 project=example -->\n```json\nbroken\n```")

    with pytest.raises(LedgerError):
        step(context, Claude(), [])
    assert "ai:running" not in hub.labels(1)


@pytest.mark.spec011_AC12
def test_a_restart_clears_the_stuck_label(hub: Hub, context: PrContext[Hub]) -> None:
    hub.queued(1)
    hub.add_pr(2, 1)
    hub.add_labels(2, ["ai:stuck"])
    step(context, Claude(), [])
    assert "ai:stuck" not in hub.labels(2)
