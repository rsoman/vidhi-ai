"""The totals of a ticket (spec 067): the adding up, the reading of closing lines, who writes the
line and each writer of a run record. No network: GitHub and Claude are stand-ins."""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.fakes import BOT
from tests.otlp_fake import ALL_KINDS, report
from tests.test_interview_same_issue import Hub as IssueHub
from tests.test_interview_same_issue import _serve as serve
from tests.test_interview_usage import _sends
from tests.test_run_ran_by import OWNER_ENV, FakeInterviewGitHub, create_through_command
from tests.totals_fake import (
    APPROVERS,
    OWNER,
    TRUSTED,
    Hub,
    context_for,
    run_record,
    status_comments,
    totals_of,
)
from vidhi.adapters.github_issues import IssueClient
from vidhi.config import wiring
from vidhi.core.context import PrContext
from vidhi.core.github import ClosingLines, GitHubError
from vidhi.core.interview import DRAFT_KIND, shown_draft
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project, load_project
from vidhi.core.run_record import read_run_records
from vidhi.core.ticket_totals import add_up, totals_line
from vidhi.services import plugin_check, ticket_totals
from vidhi.services.interactive_step import InteractiveRun, run_interactive_step
from vidhi.services.interview_failed import report_failed
from vidhi.services.page_status import run_page_status
from vidhi.services.run_step import ClaudeRun, run_step
from vidhi.services.ticket_totals import post_run_record

ROOT = Path(__file__).resolve().parents[1]
ONE_RUN = "1 run, 1 min 0 s, 10 turns, estimated cost $0.10"
RESULT: dict[str, Any] = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "num_turns": 16,
    "total_cost_usd": 0.26,
    "modelUsage": {"claude-opus-x": {"inputTokens": 1, "outputTokens": 1}},
}


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project."""
    return load_project(example_repo)


def _line(*records: str) -> str:
    """The totals line of these run record comments."""
    hub = Hub()
    for record in records:
        hub.put(1, record)
    found = read_run_records(hub.comments(1), project="example", trusted=TRUSTED)
    return totals_line(add_up(found))


def _said(outcome: Outcome) -> str:
    """Every line an outcome holds."""
    return "\n".join(line.text for line in outcome.lines)


# The adding up


@pytest.mark.spec067_AC1
def test_long_totals_are_written_in_hours(project: Project) -> None:
    """A total of an hour or more is written with its hours."""
    record = run_record(project, seconds=3600, turns=1, cost=1.0)
    assert _line(record, record) == "2 runs, 2 h 0 min 0 s, 2 turns, estimated cost $2.00"


@pytest.mark.spec067_AC8
def test_a_total_under_one_cent_is_not_shown_as_zero(project: Project) -> None:
    """A very small cost is written as less than one cent."""
    record = run_record(project, cost=0.001)
    assert _line(record, record).endswith("estimated cost less than $0.01")


@pytest.mark.spec067_AC9
def test_a_run_with_unknown_usage_and_no_time_names_all_three(project: Project) -> None:
    """A run with no known figures is counted and all three gaps are named."""
    record = run_record(project, seconds=0, counted=False)
    assert _line(record) == (
        "1 run (time not known for 1 run, turns not known for 1 run, cost not known for 1 run)"
    )


@pytest.mark.spec067_AC10
def test_a_run_without_claude_is_only_counted(project: Project) -> None:
    """A run that used no Claude adds to the count and reports no gap."""
    record = run_record(project, seconds=0, turns=0, cost=0.0, harness="none")
    assert _line(record) == "1 run"


# Closing lines, read from a PR's description


def _client(body: str, *, is_pr: bool = True, status: int = 200) -> IssueClient:
    """A real client whose GitHub holds one issue or PR with this description."""

    def answer(request: httpx.Request) -> httpx.Response:
        """The one issue, or the refusal."""
        data: dict[str, Any] = {"number": 12, "body": body}
        if is_pr:
            data["pull_request"] = {}
        return httpx.Response(status, json=data)

    return IssueClient(token="t", repository="acme/example", transport=httpx.MockTransport(answer))


EXAMPLES_THEN_REAL = [
    "```\nCloses #3\n```\nCloses #214",
    "````\n```\nCloses #3\n```\n````\nCloses #214",
    "~~~\nCloses #3\n~~~\nCloses #214",
    "<!--\nCloses #3\n-->\nCloses #214",
    "Some words <!-- as in\nCloses #3\n--> and more.\n\nCloses #214",
    "Text\n\n    Closes #3\n\nCloses #214",
    "Text\n\n    - Closes #3\n\nCloses #214",
    "Write it `\nCloses #214",
]


@pytest.mark.spec067_AC4
@pytest.mark.parametrize("body", EXAMPLES_THEN_REAL)
def test_a_closing_line_shown_as_an_example_does_not_count(body: str) -> None:
    """Only the real closing line is read, not the example above it."""
    assert _client(body).closing_lines(12) == ClosingLines(12, True, (214,))


REAL_LINES = [
    "- one\n  - two\n    - Closes #214",
    "<!--\n```\n-->\nCloses #214",
    "```inline``` code starts this line\nCloses #214",
    "The mark `<!--` is quoted.\nCloses #214",
    "A mark <!-- left open in a sentence.\nCloses #214",
    "A stray ` here\nCloses #214\nand ` another",
    "<details>\nCloses #214\n</details>",
    "Closes #214\n---",
]


@pytest.mark.spec067_AC4
@pytest.mark.parametrize("body", REAL_LINES)
def test_a_real_closing_line_counts(body: str) -> None:
    """Nearby marks and layout do not hide a real closing line."""
    assert _client(body).closing_lines(12) == ClosingLines(12, True, (214,))


@pytest.mark.spec067_AC4
@pytest.mark.parametrize("opening", ["```", "<!--"])
def test_nothing_below_an_unclosed_block_counts(opening: str) -> None:
    """A code block or comment that is never closed hides the rest of the text."""
    body = f"Closes #7\n\n{opening}\nCloses #3"
    assert _client(body).closing_lines(12) == ClosingLines(12, True, (7,))


@pytest.mark.spec067_AC4
def test_every_closing_line_of_a_pr_is_read() -> None:
    """A PR that closes two issues gives both numbers."""
    found = _client("Closes #9\nFixes #7").closing_lines(12)
    assert found is not None
    assert sorted(found.closes) == [7, 9]


@pytest.mark.spec067_AC4
def test_an_issues_text_closes_nothing() -> None:
    """A closing line written in an issue is ignored."""
    assert _client("Closes #3", is_pr=False).closing_lines(12) == ClosingLines(12, False, ())


@pytest.mark.spec067_AC4
@pytest.mark.parametrize("status", [404, 410])
def test_a_number_github_does_not_have_is_nothing(status: int) -> None:
    """A missing or deleted number gives no answer and no error."""
    assert _client("", status=status).closing_lines(12) is None


@pytest.mark.spec067_AC12
def test_any_other_failed_read_is_an_error() -> None:
    """A failure of GitHub itself is raised."""
    with pytest.raises(GitHubError):
        _client("", status=500).closing_lines(12)


@pytest.mark.spec067_AC4
def test_the_prs_that_name_an_issue_come_with_all_they_close() -> None:
    """Each PR that really closes the issue is listed with every number it closes."""
    pulls = [
        {"number": 12, "body": "Closes #7\nCloses #9"},
        {"number": 13, "body": "```\nCloses #7\n```"},
        {"number": 14, "body": None},
    ]
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=pulls))
    client = IssueClient(token="t", repository="acme/example", transport=transport)
    assert client.closers(7) == [ClosingLines(12, True, (7, 9))]


@pytest.mark.spec067_AC2
def test_finished_and_older_prs_are_found() -> None:
    """Open and finished PRs are asked for, past the first page of the list."""
    asked: list[tuple[str, str]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        """A full first page of other PRs, then the one that names the issue."""
        page = request.url.params.get("page", "1")
        asked.append((request.url.params.get("state", "open"), page))
        if page == "1":
            return httpx.Response(200, json=[{"number": n, "body": ""} for n in range(100, 200)])
        return httpx.Response(200, json=[{"number": 12, "body": "Closes #7"}])

    client = IssueClient(
        token="t", repository="acme/example", transport=httpx.MockTransport(answer)
    )
    assert client.closers(7) == [ClosingLines(12, True, (7,))]
    assert asked == [("all", "1"), ("all", "2")]


# Who writes the line


def _no_app(context: PrContext[Hub]) -> PrContext[Hub]:
    """Fail the test: no second client is wanted."""
    raise AssertionError("the posting client already writes as the App")


@pytest.mark.spec067_AC6
def test_a_record_posted_by_the_app_needs_no_second_client(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The client that posted the record also writes the totals."""
    monkeypatch.setattr(ticket_totals, "app_context", _no_app)
    hub = Hub()
    post_run_record(context_for(project, hub), 3, run_record(project), Outcome())
    assert totals_of(hub, 3) == [ONE_RUN]


@pytest.mark.spec067_AC6
def test_a_record_posted_by_an_approver_is_followed_by_a_write_as_the_app(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A record posted under a person's login has its totals written as the App."""
    hub = Hub(author=OWNER)
    hub.put(3, run_record(project))

    def as_app(context: PrContext[Hub]) -> PrContext[Hub]:
        """The same places, written as the App, whose records now count."""
        hub.author = BOT
        return replace(context, trusted=context.trusted | {BOT})

    monkeypatch.setattr(ticket_totals, "app_context", as_app)
    context = PrContext(project, hub, APPROVERS, frozenset({OWNER}))
    post_run_record(context, 3, run_record(project), Outcome())
    assert totals_of(hub, 3) == ["2 runs, 2 min 0 s, 20 turns, estimated cost $0.20"]


@pytest.mark.spec067_AC12
@pytest.mark.parametrize(
    "env", [{}, {"VIDHI_AGENT_KEY_FILE": "no-such-key.pem", "VIDHI_AGENT_APP_ID": "1"}]
)
def test_without_the_apps_access_nothing_is_written_and_the_log_says_why(
    project: Project, monkeypatch: pytest.MonkeyPatch, env: Mapping[str, str]
) -> None:
    """With no way to write as the App, only the record is posted and the log explains."""
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    hub = Hub(author=OWNER)
    outcome = Outcome()
    post_run_record(context_for(project, hub), 3, run_record(project), outcome)
    assert status_comments(hub, 3) == []
    assert len(hub.places[3]) == 1
    assert "The totals were not updated: " in _said(outcome)
    assert "the next run that ends on this ticket counts every run again." in _said(outcome)
    assert outcome.code == 0


@pytest.mark.spec067_AC6
def test_the_app_context_trusts_the_apps_records(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The App's own login is trusted when writing as the App."""
    monkeypatch.setenv("VIDHI_AGENT_TOKEN", "app-token")
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    context = PrContext(project, Hub(), APPROVERS, frozenset({OWNER}))
    assert BOT in wiring.app_context(context).trusted


def _record_sign_ins(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Stand in for GitHub on the network and note who signed each request."""
    signed: list[str] = []

    def answer(transport: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        """An empty list of comments."""
        signed.append(request.headers["Authorization"])
        return httpx.Response(200, json=[])

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", answer)
    monkeypatch.setenv("GH_TOKEN", "owner-token")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    return signed


def _owners_context(project: Project) -> PrContext[Hub]:
    """The context of a step on the owner's computer, where only the owner is trusted."""
    return PrContext(project, Hub(author=OWNER), APPROVERS, frozenset({OWNER}))


@pytest.mark.spec067_AC6
def test_the_app_context_writes_with_the_apps_token(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The second client signs in as the App, not as the owner."""
    signed = _record_sign_ins(monkeypatch)
    monkeypatch.setenv("VIDHI_AGENT_TOKEN", "app-token")
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    wiring.app_context(_owners_context(project)).github.comments(3)
    assert signed == ["Bearer app-token"]


@pytest.mark.spec067_AC2
def test_the_apps_records_count_when_its_name_is_not_set(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The App's login is learnt when its token is made, and then trusted."""
    signed = _record_sign_ins(monkeypatch)
    monkeypatch.delenv("VIDHI_AGENT_TOKEN", raising=False)
    monkeypatch.delenv("VIDHI_AGENT_SLUG", raising=False)
    made = {"VIDHI_AGENT_TOKEN": "made-token", "VIDHI_AGENT_SLUG": "acme-team"}
    monkeypatch.setattr(wiring, "mint_agent_token", lambda *args, **options: made)
    context = wiring.app_context(_owners_context(project))
    context.github.comments(3)
    assert BOT in context.trusted
    assert signed == ["Bearer made-token"]


@pytest.mark.spec067_AC6
def test_a_refused_write_in_one_place_leaves_the_others_written(project: Project) -> None:
    """One place that takes no writes does not stop the others."""
    hub = Hub(pulls={11: (3,), 12: (3,)}, unwritable={11})
    outcome = Outcome()
    post_run_record(context_for(project, hub), 12, run_record(project), outcome)
    assert totals_of(hub, 3) == [ONE_RUN]
    assert totals_of(hub, 12) == [ONE_RUN]
    assert "The status comment could not be written" in _said(outcome)


# Each writer of a run record


@pytest.mark.spec067_AC6
def test_a_team_step_updates_the_totals(project: Project) -> None:
    """A step run by the team leaves a totals line."""
    hub = Hub(pulls={7: ()})

    def claude(command: list[str], env: dict[str, str]) -> str:
        """Leave the review's result and end well."""
        hub.create_comment(7, "Done.\n<!-- harness-review v1 project=example blocking=0 -->")
        return json.dumps(RESULT)

    run_step("review", 7, context_for(project, hub), ClaudeRun(claude))
    lines = totals_of(hub, 7)
    assert len(lines) == 1
    assert lines[0].startswith("1 run")
    assert "16 turns, estimated cost $0.26" in lines[0]


@pytest.mark.spec067_AC12
@pytest.mark.parametrize("refused", ["closing lines", "list of PRs"])
def test_a_step_ends_the_same_when_the_tickets_places_cannot_be_read(
    project: Project, refused: str
) -> None:
    """The step still succeeds, writes no totals and says why."""
    hub = Hub(pulls={7: (3,)})
    if refused == "closing lines":
        hub.unlisted.add(7)
    else:
        hub.no_pull_list = True

    def claude(command: list[str], env: dict[str, str]) -> str:
        """Leave the review's result and end well."""
        marker = "<!-- harness-review v1 project=example blocking=0 nonblocking=0 -->"
        hub.create_comment(7, f"Done.\n{marker}")
        return json.dumps(RESULT)

    outcome = run_step("review", 7, context_for(project, hub), ClaudeRun(claude))
    assert outcome.code == 0
    assert totals_of(hub, 7) == []
    assert "The totals were not updated: " in _said(outcome)


@pytest.mark.spec067_AC6
def test_a_run_cut_off_before_its_final_message_changes_nothing(project: Project) -> None:
    """With no final message there is no record, and the status comment stays as it was."""
    hub = Hub(pulls={7: ()})
    hub.put(7, "**Team status**\n\n1 run\n<!-- harness-status v1 project=example -->")
    before = hub.comments(7)
    outcome = run_step("review", 7, context_for(project, hub), ClaudeRun(lambda c, e: ""))
    assert outcome.code == 1
    assert hub.comments(7) == before


@pytest.mark.spec067_AC10
def test_a_run_stopped_because_the_plugin_did_not_load_is_counted(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A run that stops before Claude starts work is still counted."""
    init = {"type": "system", "subtype": "init", "plugins": []}
    monkeypatch.setattr(plugin_check, "PREFLIGHT", lambda command, env: json.dumps(init))
    hub = Hub(pulls={7: ()})
    outcome = run_step("review", 7, context_for(project, hub), ClaudeRun(lambda c, e: ""))
    assert outcome.code == 1
    assert totals_of(hub, 7) == ["1 run"]


@pytest.mark.spec067_AC10
def test_a_page_status_run_is_counted(project: Project) -> None:
    """The product page step is counted."""
    hub = Hub(pulls={7: ()})
    run_page_status(context_for(project, hub), 7, Outcome(), round_number=1)
    assert totals_of(hub, 7) == ["1 run"]


@pytest.mark.spec067_AC6
def test_a_failed_interview_job_is_counted_with_its_own_variables(
    project: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The job that records a failed interview updates the totals with what it is given."""
    monkeypatch.setenv("GH_TOKEN", "job-token")
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    monkeypatch.setenv("HARNESS_OWNER", OWNER)
    monkeypatch.setattr(ticket_totals, "app_context", _no_app)
    hub = Hub(labels=["interview"])
    report_failed(context_for(project, hub), 30, comment_id=None, run_url="https://run/1")
    assert totals_of(hub, 30) == [
        "1 run (time not known for 1 run, turns not known for 1 run, cost not known for 1 run)"
    ]


@dataclass
class InterviewHub(Hub):
    """The hub as the terminal interview uses it: it also opens the issues."""

    tokens: list[str] = field(default_factory=list[str])

    def create_issue(
        self, title: str, body: str, labels: list[str], milestone: int | None = None
    ) -> int:
        """Open the next issue, numbered from 41."""
        number = 41 + len(self.issues_made)
        self.issues_made.append((number, title, body, labels))
        return number


def _run_interview(folder: Path, hub: InterviewHub) -> None:
    """A terminal interview of two issues that costs 0.50."""
    environ = {**OWNER_ENV, "VIDHI_AGENT_SLUG": "acme-team", "HARNESS_OWNER": OWNER}
    owner = FakeInterviewGitHub(viewer=OWNER)

    def claude(command: list[str], env: dict[str, str]) -> int:
        """Create the two issues and report the usage."""
        for _ in range(2):
            # The command only opens issues, which this hub does too.
            create_through_command(env, folder, hub)  # type: ignore[arg-type]
        _sends(report("claude-opus-x", tokens=ALL_KINDS, usd=0.5))(env)
        return 0

    def client(_project: Project, token: str) -> Any:
        """The owner's GitHub for the owner's token, else the team's."""
        return owner if token == OWNER_ENV["GITHUB_TOKEN"] else hub

    run_interactive_step(
        "issue",
        "let learners save a lesson",
        short=False,
        run=InteractiveRun(claude, interactive=True, folder=folder, environ=environ, client=client),
    )


@pytest.mark.spec067_AC13
@pytest.mark.parametrize("refused", [set[int](), {41}])
def test_a_terminal_interview_counts_on_each_issue(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch, refused: set[int]
) -> None:
    """Each issue of an interview counts the run, and only one holds its cost."""
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    monkeypatch.setenv("HARNESS_OWNER", OWNER)
    times = iter(["2026-12-07T13:20:00Z", "2026-12-07T13:20:42Z"])
    monkeypatch.setattr("vidhi.services.interactive_step.utc_now", lambda: next(times))
    hub = InterviewHub(unwritable=refused)
    _run_interview(example_repo, hub)
    assert totals_of(hub, 42) == ["1 run, 42 s (turns not known for 1 run)"]
    holder = [] if refused else ["1 run, 42 s, estimated cost $0.50 (turns not known for 1 run)"]
    assert totals_of(hub, 41) == holder


@pytest.mark.spec067_AC6
def test_every_writer_of_a_run_record_updates_the_totals() -> None:
    """No module writes a run record without also updating the totals."""
    services = ROOT / "src" / "vidhi" / "services"
    writers = [
        path.read_text(encoding="utf-8")
        for path in services.glob("*.py")
        if "format_record" in path.read_text(encoding="utf-8")
    ]
    assert len(writers) >= 5
    assert all("post_run_record" in text for text in writers)


# The status comment is not something the team said in an interview


@pytest.mark.spec067_AC7
def test_a_status_comment_does_not_end_the_shown_draft() -> None:
    """A draft stays the shown draft when a status comment follows it."""
    hub = Hub()
    hub.put(7, f"A draft.\n<!-- harness-{DRAFT_KIND} v1 project=example -->")
    hub.put(7, "**Team status**\n\n1 run\n<!-- harness-status v1 project=example -->")
    draft = hub.comments(7)[0]
    assert shown_draft(hub.comments(7), frozenset({BOT}), "example") == draft


@pytest.mark.spec067_AC7
def test_a_run_that_leaves_only_a_status_comment_brought_nothing_back(example_repo: Path) -> None:
    """A status comment does not count as an answer from the team."""
    hub = IssueHub()
    hub.label_on("interview")
    status = "**Team status**\n\n1 run\n<!-- harness-status v1 project=example -->"
    serve(example_repo, hub, comment="an answer", says=status)
    assert "Comment again" in hub.stored[-1].body
