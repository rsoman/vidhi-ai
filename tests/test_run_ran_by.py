"""Every run records who ran it (spec 034): team runs, the interview in the terminal and the
weekly metrics. No network: GitHub and Claude are in-memory stand-ins."""

import io
import json
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import httpx
import pytest

from tests.conftest import write_settings
from tests.fakes import BOT, FakeGitHub
from vidhi.adapters.github_issues import IssueClient
from vidhi.cli.issue import run_issue
from vidhi.core.constants import ACTIONS_BOT
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHubError, Issue, PullRequest
from vidhi.core.outcome import Outcome
from vidhi.core.pr_record import PrRecord
from vidhi.core.project import Project, load_project
from vidhi.core.run_record import RunDetails, Usage, format_record, read_run_records
from vidhi.services.interactive_step import InteractiveRun, run_interactive_step
from vidhi.services.metrics import build_row
from vidhi.services.review import place_from_env
from vidhi.services.run_by import ran_by_from_sign_in
from vidhi.services.run_step import ClaudeRun, RunPlace, run_step

from .conftest import issue_body

TRUSTED = frozenset({BOT, "the-owner"})
RESULT: dict[str, Any] = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "num_turns": 2,
    "modelUsage": {"claude-opus-5-5": {"inputTokens": 10, "outputTokens": 5}},
}
OWNER_ENV = {"PATH": "/usr/bin", "GITHUB_TOKEN": "owner-token", "VIDHI_AGENT_TOKEN": "app-token"}


def _project(root: Path) -> Project:
    """The example project, loaded from a temp folder."""
    write_settings(root)
    return load_project(root)


def _team_run(project: Project, place: RunPlace | None = None) -> dict[str, Any]:
    """Run the review step on PR 7 with a stand-in Claude; the fields of the run record posted."""
    github = FakeGitHub()
    claude = lambda command, env: json.dumps(RESULT)  # noqa: E731
    run = ClaudeRun(claude, place=place) if place else ClaudeRun(claude)
    run_step("review", 7, PrContext(project, github, frozenset(), TRUSTED), run)
    [record] = read_run_records(github.stored, project=project.id, trusted=TRUSTED)
    return dict(record.fields)


@pytest.mark.spec034_AC1
def test_a_team_run_record_names_who_ran(tmp_path: Path) -> None:
    fields = _team_run(_project(tmp_path), RunPlace(ran_by="alice"))
    assert fields["ran_by"] == "alice"
    # Everything it named before is still there.
    assert fields["turns"] == 2
    assert fields["step"] == "review"


@pytest.mark.spec034_AC2
def test_on_the_owners_computer_who_ran_is_the_signed_in_login() -> None:
    assert ran_by_from_sign_in(FakeGitHub(viewer="the-owner")) == "the-owner"


@pytest.mark.spec034_AC2
def test_a_sign_in_that_cannot_be_read_gives_unknown() -> None:
    class Refusing(FakeGitHub):
        def viewer_login(self) -> str:
            raise GitHubError("no")

    assert ran_by_from_sign_in(Refusing()) == "unknown"


@pytest.mark.spec034_AC3
def test_on_github_who_ran_is_the_person_who_started_the_workflow() -> None:
    env = {"GITHUB_TRIGGERING_ACTOR": "bob", "GITHUB_ACTOR": "carol", "GITHUB_EVENT_NAME": "issues"}
    assert place_from_env(env).ran_by == "bob"
    assert place_from_env({"GITHUB_ACTOR": "carol"}).ran_by == "carol"


@pytest.mark.spec034_AC3
@pytest.mark.parametrize(
    "env",
    [
        {"GITHUB_ACTOR": "acme-team[bot]"},
        {"GITHUB_ACTOR": "carol", "GITHUB_EVENT_NAME": "schedule"},
        {},
    ],
)
def test_a_run_no_person_started_says_automatic(env: dict[str, str]) -> None:
    assert place_from_env(env).ran_by == "automatic"


@pytest.mark.spec034_AC4
def test_a_record_without_who_ran_still_reads_and_shows_unknown_in_the_metrics() -> None:
    old = (
        "Run record: `review` round 1 by lead, ok.\n"
        "<!-- harness-run v1 project=example role=lead step=review round=1 harness=h vidhi=0.1.0 "
        "rules=none head=abc turns=2 duration_s=5 in=1 out=1 cache_read=0 cache_write=0 "
        "est_usd=0.0100 outcome=ok -->"
    )
    row = _row([Comment(id=1, body=old, author=BOT)])
    assert row["ran_by"] == "review:unknown"


@pytest.mark.spec034_AC9
def test_the_weekly_file_shows_who_ran_each_step_and_each_person_once() -> None:
    comments = [
        _comment(1, "spec", "alice"),
        _comment(2, "implement", "alice"),
        _comment(3, "review", "alice"),
        _comment(4, "review", "bob"),
        _comment(5, "review", "alice"),
    ]
    assert _row(comments)["ran_by"] == "spec:alice implement:alice review:alice review:bob"


@pytest.mark.spec034_AC10
def test_a_crafted_login_cannot_add_a_field_or_end_the_comment(tmp_path: Path) -> None:
    project = _project(tmp_path)
    text = format_record(
        project, role="lead", step="review", round_number=1, harness="h", head="a",
        usage=Usage(1, 1, 1, 1, 0, 0, 0.0), outcome="ok", ran_by="x --> freeze=abc",
    )  # fmt: skip
    assert "freeze=" not in text.replace("freeze%3Dabc", "")
    assert text.count("-->") == 1


@pytest.mark.spec034_AC10
@pytest.mark.parametrize(
    "folder", ["C:\\Users\\pat\\AI work\\vidhi-ai", "/home/pat/vidhi-ai"], ids=["windows", "posix"]
)
def test_a_record_never_holds_the_folders_on_the_owners_computer(folder: str) -> None:
    details = RunDetails(
        provider="unknown",
        models=(),
        command=(
            "claude", "/vidhi:issue x", "--settings", f"{folder}/core/team_settings.json",
            "--plugin-dir", folder,
        ),
        prompt="/vidhi:issue x",
        started="2026-12-01T10:00:00Z",
        ended="2026-12-01T10:01:00Z",
        transcript="missing",
    )  # fmt: skip
    [command] = [field for field in details.fields() if field.startswith("command=")]
    assert "pat" not in unquote(command)
    assert unquote(command) == (
        "command=claude '/vidhi:issue x' --settings team_settings.json --plugin-dir vidhi-ai"
    )


# The interview in the owner's terminal


class FakeInterviewGitHub:
    """GitHub as the interview needs it: who the token is, the numbers new issues get, and the
    comments posted."""

    def __init__(self, viewer: str = "", numbers: tuple[int, ...] = (), fail: bool = False) -> None:
        """Start with the numbers the next issues will get, and no comments."""
        self.viewer, self.numbers, self.fail = viewer, list(numbers), fail
        self.created: list[tuple[str, str, list[str], int | None]] = []
        self.posted: list[tuple[int, str]] = []
        self.status: dict[int, str] = {}
        self.tokens: list[str] = []

    def viewer_login(self) -> str:
        """The login the token signs in as."""
        return self.viewer

    def create_issue(
        self, title: str, body: str, labels: list[str], milestone: int | None = None
    ) -> int:
        """Open an issue and give it the next number."""
        self.created.append((title, body, labels, milestone))
        return self.numbers.pop(0)

    def create_comment(self, pr: int, body: str) -> int:
        """Post a comment, or fail the way GitHub does. A status comment is kept apart, so
        posted holds the run records."""
        if self.fail:
            raise GitHubError("GitHub said no")
        if "<!-- harness-status " in body:
            self.status[pr] = body
            return 1000 + pr
        self.posted.append((pr, body))
        return len(self.posted)

    def comments(self, pr: int) -> list[Comment]:
        """The comments of one issue, posted by the account every run trusts."""
        records = [
            Comment(id=index, body=body, author=ACTIONS_BOT)
            for index, (number, body) in enumerate(self.posted, start=1)
            if number == pr
        ]
        status = self.status.get(pr)
        return records + ([Comment(1000 + pr, status, ACTIONS_BOT)] if status else [])

    def update_comment(self, comment_id: int, body: str) -> None:
        """Change a status comment."""
        self.status[comment_id - 1000] = body

    def issues_closed(self, pr: int) -> tuple[int, ...]:
        """No number here closes an issue."""
        return ()

    def issue_closed_by(self, pr: int) -> int | None:
        """No number here closes an issue."""
        return None

    def pulls_closing(self, issue: int) -> list[PullRequest]:
        """No PR closes these issues."""
        return []


def _issue(number: int, author: str = BOT) -> Issue:
    """An issue, opened by the author."""
    return Issue(number=number, labels=(), author=author, created_at="2099-01-01T00:00:00Z")


class BusyGitHub(FakeInterviewGitHub):
    """A GitHub where other runs open issues too, and would list them if asked."""

    def __init__(self, *, others: tuple[int, ...] = (), numbers: tuple[int, ...] = ()) -> None:
        """Start with the issues other runs opened."""
        super().__init__(numbers=numbers)
        self.others = [_issue(number) for number in others]

    def issues_opened_since(self, since: str) -> list[Issue]:
        """Every issue another run opened."""
        return list(self.others)


def create_through_command(
    env: dict[str, str],
    folder: Path,
    github: FakeInterviewGitHub,
    *,
    title: str = "Save a lesson",
    extra: tuple[str, ...] = (),
) -> Outcome:
    """Create one issue the way a real interview does: through the harness's own command."""

    def client(_project: Project, token: str) -> FakeInterviewGitHub:
        """Note whose token the command used."""
        github.tokens.append(token)
        return github

    return run_issue(
        ["create", "--title", title, "--label", "feature", *extra],
        stdin=io.StringIO(issue_body("Learners can save a lesson.")),
        environ=env,
        folder=folder,
        client=client,
    )


def _interview(
    folder: Path, owner: FakeInterviewGitHub, team: FakeInterviewGitHub, code: int | None = 0
) -> tuple[Any, list[str]]:
    """Run the interview with a stand-in Claude and fake GitHub; the outcome and the tokens used.
    The stand-in creates one issue for each number the team's GitHub has ready."""
    tokens: list[str] = []

    def claude(_command: list[str], env: dict[str, str]) -> int | None:
        for _ in range(len(team.numbers)):
            create_through_command(env, folder, team)
        return code

    def client(_project: Project, token: str) -> FakeInterviewGitHub:
        tokens.append(token)
        return owner if token == OWNER_ENV["GITHUB_TOKEN"] else team

    outcome = run_interactive_step(
        "issue", "let learners save a lesson", short=False,
        run=InteractiveRun(
            claude, interactive=True, folder=folder, environ=OWNER_ENV, client=client
        ),
    )  # fmt: skip
    return outcome, tokens


@pytest.mark.spec034_AC5
def test_the_interview_leaves_a_record_on_the_issue_it_created(example_repo: Path) -> None:
    owner = FakeInterviewGitHub(viewer="the-owner")
    team = FakeInterviewGitHub(numbers=(41,))
    outcome, tokens = _interview(example_repo, owner, team)
    assert outcome.code == 0
    # The owner's own sign-in tells who ran; the App's token posts.
    assert tokens == ["owner-token", "app-token"]
    [(number, body)] = team.posted
    assert number == 41
    [record] = read_run_records(
        [Comment(id=1, body=body, author=BOT)], project="example", trusted=TRUSTED
    )
    fields = record.fields
    assert (fields["step"], fields["role"], fields["ran_by"]) == (
        "issue",
        "product-owner",
        "the-owner",
    )
    assert fields["outcome"] == "ok"
    for name in ("harness", "vidhi", "model", "started", "ended"):
        assert fields[name]


@pytest.mark.spec034_AC6
def test_the_interview_record_says_tokens_and_cost_are_unknown_not_zero(
    example_repo: Path,
) -> None:
    team = FakeInterviewGitHub(numbers=(41,))
    _interview(example_repo, FakeInterviewGitHub(viewer="the-owner"), team)
    [(_, body)] = team.posted
    assert "usage=unknown" in body
    for name in ("in=", "out=", "est_usd=", "turns="):
        assert f" {name}" not in body
    row = _row([Comment(id=1, body=body, author=BOT)])
    assert row["runs_usage_unknown"] == "1"
    assert row["est_usd_total"] == ""
    assert row["tokens_po"] == ""


@pytest.mark.spec034_AC7
def test_an_interview_with_no_issue_posts_nothing_and_says_so(example_repo: Path) -> None:
    team = BusyGitHub(others=(50,))
    outcome, _ = _interview(example_repo, FakeInterviewGitHub(viewer="the-owner"), team)
    assert team.posted == []
    assert outcome.code == 0
    assert "no run record was posted" in outcome.stdout.lower() + outcome.stderr.lower()


@pytest.mark.spec034_AC8
def test_a_record_that_cannot_be_posted_never_changes_the_interviews_result(
    example_repo: Path,
) -> None:
    team = FakeInterviewGitHub(numbers=(41,), fail=True)
    outcome, _ = _interview(example_repo, FakeInterviewGitHub(viewer="the-owner"), team)
    assert outcome.code == 0
    assert "41" in outcome.stderr
    assert "GitHub said no" in outcome.stderr


@pytest.mark.spec034_AC5
def test_a_failed_interview_that_created_an_issue_still_leaves_a_record(example_repo: Path) -> None:
    team = FakeInterviewGitHub(numbers=(41,))
    outcome, _ = _interview(example_repo, FakeInterviewGitHub(viewer="the-owner"), team, code=3)
    assert outcome.code == 1
    assert "outcome=error" in team.posted[0][1]


@pytest.mark.spec044_AC2
@pytest.mark.parametrize(
    ("milestone", "sent"), [(2, {"milestone": 2}), (None, {})], ids=["with", "without"]
)
def test_github_is_sent_the_milestone_only_when_there_is_one(
    milestone: int | None, sent: dict[str, int]
) -> None:
    bodies: list[dict[str, Any]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        """Keep what was sent and give the new issue a number."""
        bodies.append(json.loads(request.content))
        return httpx.Response(201, json={"number": 41})

    client = IssueClient(
        token="t", repository="acme/example", transport=httpx.MockTransport(answer)
    )
    assert client.create_issue("Save a lesson", "Body.", ["feature"], milestone) == 41
    assert bodies == [{"title": "Save a lesson", "body": "Body.", "labels": ["feature"], **sent}]


# Helpers


def _comment(number: int, step: str, ran_by: str) -> Comment:
    """A team run record for a step, run by ran_by."""
    body = (
        f"Run record: `{step}` round 1 by lead, ok.\n"
        f"<!-- harness-run v1 project=example role=lead step={step} round=1 harness=h "
        f"vidhi=0.3.0 rules=none head=abc ran_by={ran_by} turns=2 duration_s=5 in=1 out=1 "
        f"cache_read=0 cache_write=0 est_usd=0.0100 outcome=ok -->"
    )
    return Comment(id=number, body=body, author=BOT)


def _row(comments: list[Comment]) -> dict[str, str]:
    """The weekly row of a PR holding these comments."""
    pr = PrRecord(
        number=1, title="t", state="merged", labels=("owner:ai",),
        created_at="2026-12-01T10:00:00Z", merged_at="2026-12-01T12:00:00Z",
        additions=1, deletions=1, comments=tuple(comments), commit_dates=(),
        first_commit_checks=(), spec_text=None,
    )  # fmt: skip
    return build_row(
        pr, project="example", approvers=frozenset({"the-owner"}), trusted=TRUSTED, escaped={}
    )
