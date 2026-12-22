"""The tokens and cost of the issue interview in the terminal. A stand-in Claude Code sends the
reports to the harness's local server; GitHub is an in-memory stand-in. That a real interview
sends them is checked by hand."""

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.fakes import BOT
from tests.otlp_fake import ALL_KINDS, EMAIL, report, send
from tests.test_run_ran_by import (
    OWNER_ENV,
    TRUSTED,
    FakeInterviewGitHub,
    create_through_command,
)
from vidhi.adapters import telemetry
from vidhi.core.github import Comment
from vidhi.core.outcome import Outcome
from vidhi.core.pr_record import PrRecord
from vidhi.core.project import Project, load_project
from vidhi.core.run_record import read_run_records
from vidhi.services.interactive_step import InteractiveRun, run_interactive_step
from vidhi.services.metrics import run_metrics

Claude = Callable[[dict[str, str]], None]


def _sends(*bodies: bytes) -> Claude:
    """A Claude Code session that sends these reports."""

    def session(env: dict[str, str]) -> None:
        for body in bodies:
            send(env, body)

    return session


GOOD = _sends(report("claude-opus-5-5", tokens=ALL_KINDS, usd=0.5))


def _interview(
    folder: Path,
    session: Claude,
    *,
    issues: tuple[int, ...] = (41,),
    code: int = 0,
    team: FakeInterviewGitHub | None = None,
) -> tuple[Outcome, FakeInterviewGitHub, list[dict[str, str]]]:
    """Run the issue step with a stand-in session that creates the issues first; the outcome, the
    team's GitHub and every environment Claude Code was given."""
    team = team or FakeInterviewGitHub(numbers=issues)
    owner = FakeInterviewGitHub(viewer="the-owner")
    seen: list[dict[str, str]] = []

    def claude(command: list[str], env: dict[str, str]) -> int:
        seen.append(env)
        for _ in range(len(team.numbers)):
            create_through_command(env, folder, team)
        session(env)
        return code

    def client(_project: Project, token: str) -> FakeInterviewGitHub:
        return owner if token == OWNER_ENV["GITHUB_TOKEN"] else team

    outcome = run_interactive_step(
        "issue",
        "let learners save a lesson",
        short=False,
        run=InteractiveRun(
            claude, interactive=True, folder=folder, environ=OWNER_ENV, client=client
        ),
    )
    return outcome, team, seen


def _fields(body: str) -> dict[str, int | float | str]:
    """The fields of one posted run record."""
    [record] = read_run_records(
        [Comment(id=1, body=body, author=BOT)], project="example", trusted=TRUSTED
    )
    return record.fields


def _numbers(body: str) -> tuple[object, ...]:
    """The token counts and cost a record holds."""
    fields = _fields(body)
    return tuple(fields.get(name) for name in ("in", "out", "cache_read", "cache_write", "est_usd"))


def _printed(outcome: Outcome) -> str:
    """Every line the step printed."""
    return "\n".join(line.text for line in outcome.lines)


@pytest.mark.spec042_AC1
def test_the_record_holds_the_tokens_and_cost(example_repo: Path) -> None:
    outcome, team, _ = _interview(example_repo, GOOD)
    [(_, body)] = team.posted
    assert _numbers(body) == (100, 7, 200, 50, "0.5000")
    assert "usage=unknown" not in body
    assert " turns=" not in body
    assert outcome.code == 0
    assert "unknown" not in _printed(outcome)


@pytest.mark.spec042_AC2
def test_every_report_and_every_model_is_added_up(example_repo: Path) -> None:
    session = _sends(
        report("claude-opus-5-5", tokens=ALL_KINDS, usd=0.5),
        report("claude-haiku-5-5", tokens=ALL_KINDS, usd=0.25),
    )
    _, team, _ = _interview(example_repo, session)
    [(_, body)] = team.posted
    assert _numbers(body) == (200, 14, 400, 100, "0.7500")
    assert _fields(body)["models"] == "claude-haiku-5-5%2Cclaude-opus-5-5"


@pytest.mark.spec042_AC3
def test_a_report_without_the_runs_key_is_not_counted(example_repo: Path) -> None:
    statuses: list[int] = []

    def session(env: dict[str, str]) -> None:
        other = report("claude-opus-5-5", tokens=ALL_KINDS, usd=9.0)
        statuses.append(send(env, other, key="another-session"))
        GOOD(env)

    _, team, _ = _interview(example_repo, session)
    assert statuses == [403]
    assert _numbers(team.posted[0][1]) == (100, 7, 200, 50, "0.5000")


@pytest.mark.spec042_AC4
@pytest.mark.parametrize(
    "bodies",
    [
        (),
        (report("m", tokens=ALL_KINDS, usd=None),),
        (report("m", tokens={}, usd=0.5),),
        (report("m", tokens=ALL_KINDS, usd=0.5), b"not json"),
        (report("m", tokens=ALL_KINDS, usd=0.5), b'{"resourceMetrics": 3}'),
        (report("m", tokens={**ALL_KINDS, "thinking": 1}, usd=0.5),),
        (report("m", tokens=ALL_KINDS, usd=0.5).replace(b'Temporality": 1', b'Temporality": 2'),),
    ],
    ids=["nothing", "no cost", "no tokens", "not json", "shape", "new type", "running totals"],
)
def test_missing_or_unreadable_numbers_read_as_unknown(
    example_repo: Path, bodies: tuple[bytes, ...]
) -> None:
    outcome, team, _ = _interview(example_repo, _sends(*bodies))
    [(_, body)] = team.posted
    assert "usage=unknown" in body
    assert " in=" not in body and " est_usd=" not in body
    reasons = [line for line in _printed(outcome).splitlines() if "are unknown" in line]
    assert len(reasons) == 1
    assert outcome.code == 0


@pytest.mark.spec042_AC4
def test_another_kind_of_report_is_ignored(example_repo: Path) -> None:
    def session(env: dict[str, str]) -> None:
        send(env, b'{"resourceLogs": []}', path="/v1/logs")
        GOOD(env)

    _, team, _ = _interview(example_repo, session)
    assert _numbers(team.posted[0][1]) == (100, 7, 200, 50, "0.5000")


@pytest.mark.spec042_AC5
def test_a_counter_that_cannot_start_never_stops_the_interview(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object) -> None:
        raise OSError("no port")

    monkeypatch.setattr(telemetry, "ThreadingHTTPServer", refuse)
    outcome, team, seen = _interview(example_repo, lambda env: None)
    assert outcome.code == 0
    assert "CLAUDE_CODE_ENABLE_TELEMETRY" not in seen[0]
    assert "usage=unknown" in team.posted[0][1]
    assert "could not start" in _printed(outcome)


@pytest.mark.spec042_AC6
def test_an_interview_that_ends_with_an_error_keeps_what_was_reported(example_repo: Path) -> None:
    outcome, team, _ = _interview(example_repo, GOOD, code=3)
    [(_, body)] = team.posted
    assert "outcome=error" in body
    assert _numbers(body) == (100, 7, 200, 50, "0.5000")
    assert outcome.code == 1


@pytest.mark.spec042_AC7
@pytest.mark.spec044_AC3
def test_with_several_issues_the_lowest_holds_the_numbers(example_repo: Path) -> None:
    _, team, _ = _interview(example_repo, GOOD, issues=(43, 41, 42))
    posted = dict(team.posted)
    assert _numbers(posted[41]) == (100, 7, 200, 50, "0.5000")
    for number in (42, 43):
        assert _fields(posted[number])["usage_on"] == "41"
        assert _numbers(posted[number]) == (None,) * 5
        assert "usage=unknown" not in posted[number]


@pytest.mark.spec044_AC12
def test_no_issue_holds_them_when_the_lowest_refuses_the_record(example_repo: Path) -> None:
    class RefusingFirst(FakeInterviewGitHub):
        def create_comment(self, pr: int, body: str) -> int:
            if pr == 41:
                self.fail = True
            try:
                return super().create_comment(pr, body)
            finally:
                self.fail = False

    team = RefusingFirst(numbers=(41, 42))
    _interview(example_repo, GOOD, team=team)
    [(number, body)] = team.posted
    assert number == 42
    assert _fields(body)["usage_on"] == "41"
    assert _numbers(body) == (None,) * 5


@pytest.mark.spec042_AC10
def test_only_counts_cost_and_model_names_are_kept(example_repo: Path) -> None:
    outcome, team, _ = _interview(example_repo, GOOD)
    assert EMAIL not in team.posted[0][1]
    assert EMAIL not in _printed(outcome)


@pytest.mark.spec042_AC11
def test_the_reports_stay_on_this_computer(example_repo: Path) -> None:
    _, _, [env] = _interview(example_repo, GOOD)
    assert env["CLAUDE_CODE_ENABLE_TELEMETRY"] == "1"
    assert env["OTEL_EXPORTER_OTLP_ENDPOINT"].startswith("http://127.0.0.1:")
    assert env["OTEL_METRICS_EXPORTER"] == "otlp"
    assert env["OTEL_LOGS_EXPORTER"] == env["OTEL_TRACES_EXPORTER"] == "none"


# The weekly file


def _records(example_repo: Path, session: Claude, issues: tuple[int, ...] = (41,)) -> list[str]:
    """The record texts one interview posts, lowest issue first."""
    _, team, _ = _interview(example_repo, session, issues=issues)
    return [body for _, body in sorted(team.posted)]


def _pr(number: int, bodies: list[str], *, state: str = "merged") -> PrRecord:
    """A PR that closes an issue holding these comments."""
    comments = tuple(Comment(id=i, body=body, author=BOT) for i, body in enumerate(bodies, 1))
    return PrRecord(
        number=number, title="t", state=state, labels=("owner:ai",),
        created_at="2026-12-01T10:00:00Z",
        merged_at="2026-12-01T12:00:00Z" if state == "merged" else None,
        additions=1, deletions=1, comments=(), commit_dates=(), first_commit_checks=(),
        spec_text=None, issue_number=41, issue_comments=comments,
    )  # fmt: skip


def _rows(tmp_path: Path, *prs: PrRecord) -> list[dict[str, str]]:
    """The weekly file's rows for these PRs."""

    class Source:
        def metric_prs(self) -> list[PrRecord]:
            return list(prs)

        def escaped_defect_bodies(self) -> list[str]:
            return []

    project = load_project(tmp_path)
    out = tmp_path / "prs.csv"
    run_metrics(
        Source(), project=project, approvers=frozenset({"the-owner"}), trusted=TRUSTED, out=out
    )
    header, *lines = out.read_text(encoding="utf-8").splitlines()
    return [dict(zip(header.split(","), line.split(","), strict=True)) for line in lines]


@pytest.mark.spec042_AC8
def test_the_closing_prs_row_includes_the_interview(example_repo: Path, tmp_path: Path) -> None:
    [row] = _rows(tmp_path, _pr(7, _records(example_repo, GOOD)))
    assert row["tokens_po"] == "357"
    assert row["est_usd_total"] == "0.5000"
    assert row["runs_usage_unknown"] == "0"
    assert row["ai_runs"] == "1"
    assert row["ran_by"] == "issue:the-owner"
    # The interview's time is mostly the owner typing, so it is not counted as the team's.
    assert row["ai_duration_min"] == "0.0"


@pytest.mark.spec042_AC8
def test_an_unknown_interview_counts_as_a_run_with_unknown_usage(
    example_repo: Path, tmp_path: Path
) -> None:
    [row] = _rows(tmp_path, _pr(7, _records(example_repo, _sends())))
    assert row["runs_usage_unknown"] == "1"
    assert row["tokens_po"] == row["est_usd_total"] == ""


@pytest.mark.spec042_AC8
def test_a_record_that_points_to_another_issue_counts_as_neither(
    example_repo: Path, tmp_path: Path
) -> None:
    pointer = _records(example_repo, GOOD, issues=(40, 41))[1]
    [row] = _rows(tmp_path, _pr(7, [pointer]))
    assert row["ai_runs"] == "0"
    assert row["runs_usage_unknown"] == "0"
    assert row["tokens_po"] == ""


@pytest.mark.spec042_AC8
def test_two_merged_prs_closing_one_issue_count_it_once(example_repo: Path, tmp_path: Path) -> None:
    records = _records(example_repo, GOOD)
    first, second = _rows(tmp_path, _pr(8, records), _pr(7, records))
    assert (first["number"], first["tokens_po"]) == ("7", "357")
    assert (second["number"], second["tokens_po"]) == ("8", "")


@pytest.mark.spec042_AC9
@pytest.mark.parametrize("state", ["open", "closed"])
def test_an_issue_no_merged_pr_closes_is_not_in_the_file(
    example_repo: Path, tmp_path: Path, state: str
) -> None:
    [row] = _rows(tmp_path, _pr(7, _records(example_repo, GOOD), state=state))
    assert row["tokens_po"] == ""
    assert row["ai_runs"] == "0"
