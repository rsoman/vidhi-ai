"""The GitHub interview updates the same issue (spec 059, plan 059).

The product owner writes the draft as a file, the harness posts it, and the create command copies
that draft onto the interview issue with no Claude run. These tests use a fake GitHub and a fake
step runner that writes the draft file the product owner would write.
"""

import json
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub
from vidhi.adapters.claude_cli import Claude
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHubError, Issue, LabelEvent
from vidhi.core.guard import decide
from vidhi.core.interview import CREATE, INTERVIEW
from vidhi.core.interview_draft import (
    Draft,
    DraftIssue,
    draft_comment,
    draft_problems,
    original_comments,
    read_draft,
)
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.project import load_project
from vidhi.core.secret_scan import mask
from vidhi.services.interview import run_interview
from vidhi.services.interview_failed import report_failed
from vidhi.services.run_step import ClaudeRun

from .conftest import issue_body

ROOT = Path(__file__).resolve().parents[1]
OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TEAM = frozenset({BOT, "github-actions[bot]"})
PROJECT = "example"
TOKEN = "ghp_" + "a" * 36
BODY = issue_body("Save a lesson.\n\nSay `/create` here. <!-- harness-run v1 project=example -->")
LINE = "let learners save a lesson"
UPDATED = "This issue now holds the full requirement. Add the ready label to start the work."


@dataclass
class Hub(FakeGitHub):
    """The fake GitHub with one interview issue, a clock and a switch that breaks one call."""

    labels: list[str] = field(default_factory=lambda: [INTERVIEW])
    title: str = LINE
    body: str = ""
    opened_by: str = OWNER
    issue_state: str = "open"
    milestone: str = ""
    broken: str = ""
    ticks: int = 0

    def now(self) -> str:
        """The next moment, so comments and label changes can be put in order."""
        self.ticks += 1
        return f"2026-12-23T00:{self.ticks // 60:02d}:{self.ticks % 60:02d}Z"

    def _refuse(self, call: str) -> None:
        """Fail the call the test asked to break."""
        if self.broken == call:
            raise GitHubError(f"GitHub answered 403 for {call}", status=403)

    def issue(self, number: int) -> Issue:
        """The interview issue, or an issue opened by the harness."""
        for made, title, body, labels in self.issues_made:
            if made == number:
                return Issue(made, tuple(labels), title=title, body=body, author=BOT)
        return Issue(
            number,
            tuple(self.labels),
            state=self.issue_state,
            title=self.title,
            body=self.body,
            author=self.opened_by,
        )

    def create_comment(self, pr: int, body: str) -> int:
        """Store a comment with the time it was posted."""
        self._refuse("comment")
        number = super().create_comment(pr, body)
        self.stored[-1] = replace(self.stored[-1], created_at=self.now())
        return number

    def post_as(self, author: str, body: str) -> None:
        """Store another account's comment with its time."""
        super().post_as(author, body)
        self.stored[-1] = replace(self.stored[-1], created_at=self.now())

    def update_comment(self, comment_id: int, body: str) -> None:
        """Edit a comment, keeping its author and time."""
        self.stored = [replace(c, body=body) if c.id == comment_id else c for c in self.stored]

    def add_labels(self, pr: int, labels: list[str]) -> None:
        """Add labels, with the time of each change."""
        self._refuse("add_labels")
        for label in labels:
            if label not in self.labels:
                self.labels.append(label)
                self.events.append(LabelEvent("labeled", label, self.author, self.now()))

    def remove_label(self, pr: int, label: str) -> None:
        """Take a label off."""
        self._refuse(f"remove:{label}")
        if label in self.labels:
            self.labels.remove(label)
            self.events.append(LabelEvent("unlabeled", label, self.author, self.now()))

    def label_on(self, label: str, by: str = OWNER) -> None:
        """A person puts a label on."""
        if label not in self.labels:
            self.labels.append(label)
        self.events.append(LabelEvent("labeled", label, by, self.now()))

    def edit_issue(
        self, number: int, *, title: str, body: str, milestone: int | None = None
    ) -> None:
        """Change the interview issue."""
        self._refuse("edit_issue")
        self.title, self.body = title, body
        if milestone is not None:
            self.milestone = next(n for n, i in self.open_milestones().items() if i == milestone)

    def open_milestones(self) -> dict[str, int]:
        """The open milestones by name."""
        return {"v1": 3}

    def label_names(self) -> list[str]:
        """The repository's labels."""
        self._refuse("label_names")
        return ["feature", "bug", "backlog", "ready", INTERVIEW, "ai:pipeline", "area:ui"]

    def issues_by(self, login: str) -> list[Issue]:
        """The issues an account opened."""
        return [self.issue(made) for made, *_ in self.issues_made if login == BOT]

    def create_issue(
        self, title: str, body: str, labels: list[str], milestone: int | None = None
    ) -> int:
        """Open an issue."""
        self._refuse("create_issue")
        return super().create_issue(title, body, labels)


def _draft(*bodies: str, labels: tuple[str, ...] = ("feature",), milestone: str = "") -> Draft:
    """A draft with one issue per body."""
    issues = tuple(
        DraftIssue(f"Save a lesson {n}", body, labels, milestone)
        for n, body in enumerate(map(issue_body, bodies) if bodies else [BODY], start=1)
    )
    return Draft(issues, questions=4)


def _as_file(draft: Draft) -> str:
    """The draft as the file the product owner writes."""
    return json.dumps(
        {
            "questions": draft.questions,
            "issues": [
                {
                    "title": i.title,
                    "body": i.body,
                    "labels": list(i.labels),
                    "milestone": i.milestone,
                }
                for i in draft.issues
            ],
        }
    )


class Steps:
    """A product owner that writes the given file, if any, and may post a comment itself."""

    def __init__(self, hub: Hub, file: str = "", says: str = "", code: int = 0) -> None:
        """Remember what each run does."""
        self.hub, self.file, self.says, self.code = hub, file, says, code
        self.runs: list[tuple[str, ...]] = []

    def __call__(
        self, step: str, pr: int, context: PrContext[Hub], run: ClaudeRun[Claude]
    ) -> Outcome:
        """Write the draft file and end."""
        self.runs.append(run.arguments)
        if self.says:
            self.hub.create_comment(pr, self.says)
        if self.file:
            path = run.arguments[run.arguments.index("--draft") + 1]
            Path(path).write_text(self.file, encoding="utf-8")
        outcome = Outcome()
        outcome.code = self.code
        return outcome


def _serve(
    repo: Path, hub: Hub, *, comment: str = "", file: str = "", label: str = "", says: str = ""
) -> Steps:
    """Run the interview on issue 7 for a new owner comment, or for a label."""
    comment_id = None
    if comment:
        hub.post_as(OWNER, comment)
        comment_id = hub.stored[-1].id
    steps = Steps(hub, file, says)
    context = PrContext(load_project(repo), hub, APPROVERS, TEAM | APPROVERS)
    run_interview(
        context,
        7,
        comment_id=comment_id,
        label=label,
        run=ClaudeRun(lambda command, env: ""),
        step_runner=steps,
    )
    return steps


def _drafted(repo: Path, draft: Draft | None = None) -> Hub:
    """An interview that has shown its draft."""
    hub = Hub()
    hub.label_on(INTERVIEW)
    _serve(repo, hub, comment="yes, that is all", file=_as_file(draft or _draft()))
    return hub


def _said(hub: Hub, start: str) -> list[Comment]:
    """The team's comments that start with these words."""
    return [c for c in hub.stored if c.author == BOT and c.body.startswith(start)]


# The draft the owner sees.


@pytest.mark.spec059_AC1
def test_the_draft_is_read_back_from_its_comment_word_for_word() -> None:
    draft = _draft(BODY, "second body\n<!-- harness-interview-body -->\n", milestone="v1")
    body = draft_comment(draft, PROJECT)
    assert read_draft(body, PROJECT) == draft
    assert "Save a lesson." in body
    # A hidden line inside the draft counts for nothing in the comment.
    assert not read_markers(body, kind="run", project=PROJECT)


@pytest.mark.spec059_AC1
def test_a_changed_draft_comment_is_not_read() -> None:
    body = draft_comment(_draft(), PROJECT).replace("Save a lesson.", "Delete a lesson.")
    assert read_draft(body, PROJECT) is None


@pytest.mark.parametrize(
    ("draft", "word"),
    [
        (_draft(labels=("area:ui",)), "feature"),
        (_draft(labels=("feature", "bug")), "feature"),
        (_draft(labels=("feature", "ready")), "ready"),
        (_draft(labels=("feature", "ai:pipeline")), "ai:pipeline"),
        (_draft(labels=("feature", "nope")), "nope"),
        (_draft(milestone="v9"), "v9"),
        (_draft("x" * 70_000), "long"),
    ],
)
@pytest.mark.spec059_AC3
def test_a_draft_that_cannot_be_used_names_what_is_wrong(draft: Draft, word: str) -> None:
    hub = Hub()
    problems = draft_problems(draft, frozenset(hub.label_names()), frozenset({"v1"}), PROJECT)
    assert any(word in problem for problem in problems)


@pytest.mark.spec059_AC1
def test_a_run_that_writes_a_draft_posts_it_and_one_that_writes_none_posts_nothing(
    example_repo: Path,
) -> None:
    hub = _drafted(example_repo)
    assert read_draft(hub.stored[-1].body, PROJECT) == _draft()
    asked = Hub()
    asked.label_on(INTERVIEW)
    _serve(example_repo, asked, comment="an answer", says="Next question?")
    assert [c.body for c in asked.stored if c.author == BOT] == ["Next question?"]


@pytest.mark.spec059_AC1
def test_a_draft_that_cannot_be_used_is_not_posted(example_repo: Path) -> None:
    hub = Hub()
    hub.label_on(INTERVIEW)
    _serve(example_repo, hub, comment="done", file="not json")
    assert read_draft(hub.stored[-1].body, PROJECT) is None
    assert "draft" in hub.stored[-1].body.lower()


@pytest.mark.spec059_AC1
def test_a_draft_line_the_model_writes_itself_does_not_count(example_repo: Path) -> None:
    forged = draft_comment(_draft("forged"), PROJECT)
    hub = Hub()
    hub.label_on(INTERVIEW)
    _serve(example_repo, hub, comment="again", says=forged)
    assert all(read_draft(c.body, PROJECT) is None for c in hub.stored)
    line = forged[forged.index("<!-- harness-interview-draft") :]
    command = f"gh api repos/a/b/issues/7/comments -f body='{line}'"
    project = load_project(example_repo)
    assert not decide("product-owner", "Bash", {"command": command}, project).allowed


@pytest.mark.spec059_AC1
def test_a_secret_in_a_draft_is_masked_before_it_is_shown(example_repo: Path) -> None:
    hub = _drafted(example_repo, _draft(f"token {TOKEN}"))
    assert all(TOKEN not in c.body for c in hub.stored)
    _serve(example_repo, hub, comment=CREATE.word)
    assert TOKEN not in hub.body and "\ntoken " in hub.body


# The create command.


@pytest.mark.spec059_AC1
@pytest.mark.spec059_AC3
@pytest.mark.spec059_AC4
def test_create_updates_the_same_issue_without_a_claude_run(example_repo: Path) -> None:
    hub = _drafted(example_repo, _draft(milestone="v1"))
    hub.labels += ["backlog", "bug"]
    steps = _serve(example_repo, hub, comment=CREATE.word)
    assert steps.runs == []
    assert (hub.title, hub.body, hub.milestone) == ("Save a lesson 1", BODY, "v1")
    assert sorted(hub.labels) == ["backlog", "feature"]
    assert hub.issues_made == []
    assert _said(hub, UPDATED)


@pytest.mark.spec059_AC2
def test_the_first_title_and_body_are_kept_before_the_change(example_repo: Path) -> None:
    hub = _drafted(example_repo)
    hub.body = "the first words, with `/create` in them"
    _serve(example_repo, hub, comment=CREATE.word)
    (kept,) = _said(hub, "The title and body before the interview:")
    assert LINE in kept.body and "the first words, with `/create` in them" in kept.body
    assert hub.stored.index(kept) < hub.stored.index(_said(hub, UPDATED)[0])


@pytest.mark.spec059_AC2
def test_a_text_too_long_for_one_comment_is_kept_in_numbered_parts() -> None:
    body = "a" * 65_000 + "END"
    parts = original_comments(LINE, body, PROJECT, draft_id=5)
    assert len(parts) == 2 and all(len(part) <= 65_000 for part in parts)
    assert "part 1 of 2" in parts[0] and "END" in parts[1]
    assert sum(part.count("a") for part in parts) >= 65_000


@pytest.mark.spec059_AC3
def test_the_issue_keeps_its_milestone_when_the_draft_names_none(example_repo: Path) -> None:
    hub = _drafted(example_repo)
    hub.milestone = "v1"
    _serve(example_repo, hub, comment=CREATE.word)
    assert hub.milestone == "v1"


@pytest.mark.spec059_AC5
@pytest.mark.spec059_AC11
def test_a_split_line_updates_this_issue_and_opens_the_others(example_repo: Path) -> None:
    hub = _drafted(example_repo, _draft("first", "second"))
    _serve(example_repo, hub, comment=CREATE.word)
    assert hub.body == issue_body("first")
    ((number, title, body, labels),) = hub.issues_made
    assert (title, labels) == ("Save a lesson 2", ["feature"]) and body.startswith(
        issue_body("second")
    )
    assert f"#{number}" in _said(hub, UPDATED)[0].body
    counts = [
        m for c in hub.stored for m in read_markers(c.body, kind="questions", project=PROJECT)
    ]
    assert [m.fields["count"] for m in counts] == [4]


@pytest.mark.spec059_AC6
@pytest.mark.spec059_AC7
@pytest.mark.spec059_AC11
@pytest.mark.parametrize(
    "broken", ["create_issue", "edit_issue", "add_labels", f"remove:{INTERVIEW}"]
)
def test_a_refused_part_is_named_and_done_by_the_next_create(
    example_repo: Path, broken: str
) -> None:
    hub = _drafted(example_repo, _draft("first", "second"))
    hub.broken = broken
    _serve(example_repo, hub, comment=CREATE.word)
    assert INTERVIEW in hub.labels
    (note,) = _said(hub, "Not finished:")
    assert f"{CREATE.word} to try again" in note.body
    hub.broken = ""
    changed = _serve(example_repo, hub, comment="change the title")
    assert changed.runs == []
    _serve(example_repo, hub, comment=CREATE.word)
    assert INTERVIEW not in hub.labels and hub.body == issue_body("first")
    assert len(hub.issues_made) == 1
    assert len(_said(hub, "The title and body before the interview:")) == 1
    assert LINE in _said(hub, "The title and body before the interview:")[0].body
    assert len(_said(hub, UPDATED)) == 1


@pytest.mark.spec059_AC7
def test_a_later_interview_on_the_same_issue_starts_clean(example_repo: Path) -> None:
    hub = _drafted(example_repo)
    _serve(example_repo, hub, comment=CREATE.word)
    hub.label_on(INTERVIEW)
    assert _serve(example_repo, hub, comment="change it").runs
    early = _serve(example_repo, hub, comment=CREATE.word)
    assert early.runs == [] and "draft comes first" in hub.stored[-1].body


@pytest.mark.spec059_AC7
def test_a_create_sent_before_the_draft_appeared_is_too_early(example_repo: Path) -> None:
    hub = Hub()
    hub.label_on(INTERVIEW)
    hub.post_as(OWNER, CREATE.word)
    early = hub.stored[-1].id
    _serve(example_repo, hub, comment="last answer", file=_as_file(_draft()))
    context = PrContext(load_project(example_repo), hub, APPROVERS, TEAM | APPROVERS)
    run_interview(
        context, 7, comment_id=early, run=ClaudeRun(lambda c, e: ""), step_runner=Steps(hub)
    )
    assert hub.title == LINE and INTERVIEW in hub.labels


# The labels and who may be interviewed.


@pytest.mark.spec059_AC8
@pytest.mark.parametrize("label", ["ready", INTERVIEW])
def test_ready_and_interview_never_stay_together(example_repo: Path, label: str) -> None:
    hub = Hub()
    hub.label_on(INTERVIEW)
    hub.label_on("ready")
    steps = _serve(example_repo, hub, label=label)
    assert "ready" not in hub.labels and INTERVIEW in hub.labels
    assert len(_said(hub, "This issue is still in its interview.")) == 1
    assert bool(steps.runs) is (label == INTERVIEW)


@pytest.mark.spec059_AC8
@pytest.mark.parametrize("started", ["ai:pipeline", "ai:queued", "ai:running"])
def test_no_interview_on_an_issue_whose_work_started(example_repo: Path, started: str) -> None:
    hub = Hub()
    hub.label_on(INTERVIEW)
    hub.label_on(started)
    steps = _serve(example_repo, hub, label=INTERVIEW)
    assert steps.runs == [] and INTERVIEW not in hub.labels and started in hub.labels
    assert _said(hub, "Work on this issue has already started")


@pytest.mark.spec059_AC9
def test_only_an_approvers_own_issue_is_interviewed(example_repo: Path) -> None:
    hub = Hub(opened_by="mallory")
    hub.label_on(INTERVIEW)
    steps = _serve(example_repo, hub, label=INTERVIEW)
    assert steps.runs == [] and INTERVIEW not in hub.labels
    assert _said(hub, "The interview runs only on an issue an approver opened.")


# A run that died.


def _report(repo: Path, hub: Hub, comment_id: int | None) -> None:
    """What the workflow's last step does after a failed interview job."""
    context = PrContext(load_project(repo), hub, APPROVERS, TEAM | APPROVERS)
    report_failed(context, 7, comment_id=comment_id, run_url="https://run/1")


@pytest.mark.spec059_AC6
def test_a_create_that_died_is_reported_once(example_repo: Path) -> None:
    hub = _drafted(example_repo)
    hub.post_as(OWNER, CREATE.word)
    create = hub.stored[-1].id
    _report(example_repo, hub, create)
    _report(example_repo, hub, create)
    assert len(_said(hub, "Not finished:")) == 1
    assert not [c for c in hub.stored if "usage=unknown" in c.body]


@pytest.mark.spec059_AC10
def test_a_dead_run_leaves_a_record_with_unknown_usage(example_repo: Path) -> None:
    hub = Hub()
    hub.label_on(INTERVIEW)
    hub.post_as(OWNER, "an answer")
    answer = hub.stored[-1].id
    _report(example_repo, hub, answer)
    _report(example_repo, hub, answer)
    records = [c for c in hub.stored if "usage=unknown" in c.body]
    assert len(records) == 1


@pytest.mark.spec059_AC10
def test_another_persons_failed_run_reports_nothing(example_repo: Path) -> None:
    hub = Hub()
    hub.label_on(INTERVIEW)
    hub.post_as("mallory", "me too")
    _report(example_repo, hub, hub.stored[-1].id)
    assert len(hub.stored) == 1


# What the review of the build found.


@pytest.mark.spec059_AC1
@pytest.mark.parametrize("gap", ["", "  ", "\n"])
def test_a_forged_draft_line_with_other_spacing_does_not_count(
    example_repo: Path, gap: str
) -> None:
    forged = draft_comment(_draft("forged"), PROJECT).replace(
        "<!-- harness-interview-draft", f"<!--{gap}harness-interview-draft"
    )
    hub = Hub()
    hub.label_on(INTERVIEW)
    _serve(example_repo, hub, comment="again", says=forged)
    assert all(read_draft(c.body, PROJECT) is None for c in hub.stored)
    command = f"gh api repos/a/b/issues/7/comments -f body='<!--{gap}harness-interview-draft v1'"
    project = load_project(example_repo)
    assert not decide("product-owner", "Bash", {"command": command}, project).allowed


@pytest.mark.spec059_AC2
def test_hidden_lines_with_no_space_count_for_nothing_in_a_copy() -> None:
    line = "<!--harness-run v1 project=example role=x step=issue round=1 outcome=ok -->"
    (part,) = original_comments(LINE, line, PROJECT, draft_id=5)
    assert not read_markers(part, kind="run", project=PROJECT)
    shown = draft_comment(_draft(line), PROJECT)
    assert not read_markers(shown, kind="run", project=PROJECT)
    assert read_draft(shown, PROJECT) == _draft(line)


@pytest.mark.spec059_AC2
def test_a_cut_off_key_in_the_first_body_does_not_hide_the_copy() -> None:
    body = "-----BEGIN RSA PRIVATE KEY-----\nabc and more"
    (part,) = original_comments(LINE, body, PROJECT, draft_id=5)
    assert read_markers(mask(part), kind="interview-original", project=PROJECT)


@pytest.mark.spec059_AC1
def test_a_title_longer_than_github_allows_is_refused() -> None:
    draft = Draft((DraftIssue("t" * 257, "body", ("feature",)),))
    problems = draft_problems(draft, frozenset({"feature"}), frozenset(), PROJECT)
    assert any("title" in problem for problem in problems)


@pytest.mark.spec059_AC1
def test_a_refused_new_draft_ends_the_old_one(example_repo: Path) -> None:
    hub = _drafted(example_repo)
    _serve(example_repo, hub, comment="change it", file="not json")
    _serve(example_repo, hub, comment=CREATE.word)
    assert hub.title == LINE and "draft comes first" in hub.stored[-1].body


@pytest.mark.spec059_AC6
def test_a_run_that_brings_nothing_back_says_so(example_repo: Path) -> None:
    hub = Hub()
    hub.label_on(INTERVIEW)
    _serve(example_repo, hub, comment="an answer")
    assert "Comment again" in hub.stored[-1].body


@pytest.mark.spec059_AC6
def test_a_draft_that_cannot_be_posted_says_so(example_repo: Path) -> None:
    hub = Hub()
    hub.label_on(INTERVIEW)
    hub.broken = "label_names"
    _serve(example_repo, hub, comment="that is all", file=_as_file(_draft()))
    assert "Comment again" in hub.stored[-1].body


@pytest.mark.spec059_AC1
def test_a_draft_comment_the_run_edits_is_spoilt(example_repo: Path) -> None:
    hub = _drafted(example_repo)
    drafted = hub.stored[-1]
    forged = draft_comment(_draft("forged"), PROJECT)

    class Editing(Steps):
        """A run that rewrites the draft comment instead of posting one."""

        def __call__(
            self, step: str, pr: int, context: PrContext[Hub], run: ClaudeRun[Claude]
        ) -> Outcome:
            """Edit the old draft and end."""
            self.hub.update_comment(drafted.id, forged)
            return Outcome()

    hub.post_as(OWNER, "change it")
    context = PrContext(load_project(example_repo), hub, APPROVERS, TEAM | APPROVERS)
    run_interview(
        context,
        7,
        comment_id=hub.stored[-1].id,
        run=ClaudeRun(lambda c, e: ""),
        step_runner=Editing(hub),
    )
    assert all(read_draft(c.body, PROJECT) is None for c in hub.stored)


@pytest.mark.spec059_AC10
@pytest.mark.parametrize(("label", "ran"), [("ready", "failure"), ("", "skipped")])
def test_a_job_that_never_ran_claude_leaves_no_record(
    example_repo: Path, label: str, ran: str
) -> None:
    hub = Hub()
    hub.label_on(INTERVIEW)
    context = PrContext(load_project(example_repo), hub, APPROVERS, TEAM | APPROVERS)
    report_failed(context, 7, comment_id=None, run_url="https://run/1", label=label, ran=ran)
    assert hub.stored == []


# The workflow and the words.


@pytest.mark.spec059_AC6
@pytest.mark.spec059_AC8
def test_the_job_runs_on_ready_and_reports_a_failure() -> None:
    text = (ROOT / ".github" / "workflows" / "step.yml").read_text(encoding="utf-8")
    job = text[text.index("\n  interview:\n") :]
    job = job[: job.index("\n  # Describing an existing project")]
    assert "github.event.label.name == 'ready'" in job
    assert "harness-pipeline interview-failed" in job
    assert "failure() || cancelled()" in job


@pytest.mark.spec059_AC4
@pytest.mark.spec059_AC12
def test_the_skills_and_the_guide_say_the_issue_is_updated() -> None:
    issue = (ROOT / "skills" / "issue" / "SKILL.md").read_text(encoding="utf-8")
    spec = (ROOT / "skills" / "spec" / "SKILL.md").read_text(encoding="utf-8")
    guide = (ROOT / "docs" / "setup-guide.md").read_text(encoding="utf-8")
    assert "--draft" in issue and "--create" not in issue and "Write tool" in issue
    assert "body is the requirement" in spec
    assert "interview issue is updated" in guide and "interview issue is closed" not in guide
