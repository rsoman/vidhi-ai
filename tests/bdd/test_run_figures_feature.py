"""Steps for the figures in a run record's first line. Claude and GitHub are in-memory stand-ins
and every time is fixed."""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.bdd.source_steps import OPENED
from tests.fakes import BOT, REVIEW_LINES, FakeGitHub, with_result
from tests.otlp_fake import ALL_KINDS, report
from tests.test_interview_usage import _interview, _sends
from vidhi.core.context import PrContext
from vidhi.core.outcome import Outcome
from vidhi.core.pr_record import PrRecord
from vidhi.core.project import Project, load_project
from vidhi.core.run_record import TIME_FORMAT, Usage, format_record, read_run_records, vidhi_version
from vidhi.services import plugin_check
from vidhi.services.export import pr_export
from vidhi.services.metrics import run_metrics
from vidhi.services.page_status import run_page_status
from vidhi.services.run_step import ClaudeRun, RunPlace, run_step

scenarios("run_record_figures.feature")

TRUSTED = frozenset({BOT, "the-owner"})
APPROVERS = frozenset({"the-owner"})
FIGURES = "42 s, 16 turns, estimated cost $0.26"
RUN_URL = "https://github.com/acme/example/actions/runs/1"
ON_GITHUB = RunPlace(ran_on="github", run_url=RUN_URL)
START = "2026-12-07T13:20:00Z"
# What version 0.2.0 accepts as a whole run record.
OLD_WHOLE_RECORD = re.compile(r"(?:Run record: [^\n]*\n)?<!-- harness-run v1 [^<>]* -->")


@dataclass
class World:
    """What one scenario sets up and what came out of it."""

    project: Project
    result: dict[str, Any] = field(default_factory=dict[str, Any])
    seconds: int = 0
    session_cost: float | None = None
    records: list[str] = field(default_factory=list[str])
    other_records: list[str] = field(default_factory=list[str])
    posted: dict[int, str] = field(default_factory=dict[int, str])
    outputs: list[tuple[list[dict[str, str]], list[dict[str, object]], int]] = field(
        default_factory=list[tuple[list[dict[str, str]], list[dict[str, object]], int]]
    )
    runs: list[tuple[Outcome, FakeGitHub]] = field(default_factory=list[tuple[Outcome, FakeGitHub]])


@pytest.fixture
def world(example_repo: Path) -> World:
    """A fresh example project for one scenario."""
    return World(load_project(example_repo))


def _first_line(body: str) -> str:
    """The line of a run record that people see."""
    return body.split("\n", 1)[0]


def _last_record(github: FakeGitHub) -> str:
    """The newest run record comment on the PR."""
    return [c.body for c in github.stored if "<!-- harness-run " in c.body][-1]


def _result(subtype: str, turns: int, cost: float) -> dict[str, Any]:
    """Claude's final message for a run."""
    return {
        "type": "result",
        "subtype": subtype,
        "num_turns": turns,
        "total_cost_usd": cost,
        "modelUsage": {"claude-opus-x": {"inputTokens": 1, "outputTokens": 1}},
    }


def _fixed_times(monkeypatch: pytest.MonkeyPatch, module: str, seconds: int) -> None:
    """Make the module's clock say a run started at START and ended this many seconds later."""
    end = datetime.strptime(START, TIME_FORMAT) + timedelta(seconds=seconds)
    times = [START, end.strftime(TIME_FORMAT)]
    calls: list[str] = []

    def now() -> str:
        """The start time first, then the end time, for each run."""
        calls.append(times[len(calls) % 2])
        return calls[-1]

    monkeypatch.setattr(f"vidhi.services.{module}.utc_now", now)


def _run(
    world: World,
    step: str,
    place: RunPlace,
    monkeypatch: pytest.MonkeyPatch,
    github: FakeGitHub | None = None,
) -> tuple[Outcome, FakeGitHub]:
    """Run one step on PR 7 with the scenario's run."""
    github = github or FakeGitHub()
    _fixed_times(monkeypatch, "run_step", world.seconds)
    claude = lambda command, env: json.dumps(world.result)  # noqa: E731
    context = PrContext(world.project, github, APPROVERS, TRUSTED)
    finishes = world.result.get("subtype") == "success"
    team = with_result(github, step, claude) if finishes and step in REVIEW_LINES else claude
    outcome = run_step(step, 7, context, ClaudeRun(team, place=place))
    return outcome, github


def _record(
    world: World,
    usage: Usage,
    *,
    step: str = "review",
    round_number: int = 1,
) -> str:
    """A run record as the harness writes it."""
    return format_record(
        world.project,
        role="lead-engineer",
        step=step,
        round_number=round_number,
        harness="h",
        head="abc",
        usage=usage,
        outcome="ok",
    )


def _usage(seconds: int = 42, turns: int | None = 16, cost: float = 0.2612) -> Usage:
    """A run's usage with the figures that matter here."""
    return Usage(turns, seconds, 1, 1, 0, 0, cost)


CASES: dict[str, Usage] = {
    "42 seconds, 16 turns and no cost": _usage(cost=0.0),
    "0 seconds, 16 turns and a cost of 0.26": _usage(seconds=0, cost=0.26),
    "42 seconds, 16 turns and a cost of 0.2612": _usage(),
    "the turns are zero": _usage(turns=0),
    "the turns are not counted": _usage(turns=None),
    "the usage is not known": Usage(16, 42, 1, 1, 0, 0, 0.2612, counted=False),
    "the numbers are held on another issue": Usage(16, 42, 1, 1, 0, 0, 0.2612, usage_on=41),
}


def _without_figures(body: str) -> str:
    """The same record as it was written before the figures."""
    assert f" {FIGURES}." in _first_line(body), "the record has no figures to take out"
    return body.replace(f" {FIGURES}.", "", 1)


# Given


@given(
    parsers.parse(
        "a run that reports {turns:d} turns, a cost of {cost} and takes {seconds:d} seconds"
    )
)
def a_run(world: World, turns: int, cost: str, seconds: int) -> None:
    """A run that ends well."""
    world.result, world.seconds = _result("success", turns, float(cost)), seconds


@given(
    parsers.parse(
        "a run that reaches its turn limit after {seconds:d} seconds, {turns:d} turns and a cost "
        "of {cost}"
    )
)
def a_stuck_run(world: World, seconds: int, turns: int, cost: str) -> None:
    """A run that Claude stopped at its turn limit."""
    world.result, world.seconds = _result("error_max_turns", turns, float(cost)), seconds


@given(parsers.parse("a terminal interview of {seconds:d} seconds that costs {cost}"))
def an_interview(world: World, seconds: int, cost: str) -> None:
    """An interview whose session reports its cost."""
    world.seconds, world.session_cost = seconds, float(cost)


@given(parsers.parse("a terminal interview of {seconds:d} seconds whose cost is not known"))
def an_interview_without_cost(world: World, seconds: int) -> None:
    """An interview whose session reports nothing."""
    world.seconds, world.session_cost = seconds, None


@given("the plugin does not load")
def no_plugin(monkeypatch: pytest.MonkeyPatch) -> None:
    """Claude Code starts but does not load the harness's plugin."""
    init = {"type": "system", "subtype": "init", "plugins": []}
    monkeypatch.setattr(plugin_check, "PREFLIGHT", lambda command, env: json.dumps(init))


@given("a PR whose run records have the figures")
def records_with_figures(world: World) -> None:
    """One record for each of two team steps."""
    world.records = [_record(world, _usage(), step=step) for step in ("implement", "review")]


@given(parsers.parse('a PR with {count:d} earlier "{step}" record that has the figures'))
@given(parsers.parse('a PR with {count:d} earlier "{step}" records that have the figures'))
def earlier_records(world: World, count: int, step: str) -> None:
    """Earlier rounds of one step."""
    world.records = [
        _record(world, _usage(), step=step, round_number=number) for number in range(1, count + 1)
    ]


@given("a damaged run record that has the figures")
def damaged_record(world: World) -> None:
    """A whole record comment whose round is not a number."""
    world.records = [_record(world, _usage()).replace("round=1 ", "round=x ")]


@given("the same PR with records that do not have them")
@given("the same damaged record without them")
def records_without_figures(world: World) -> None:
    """The same records as written before the figures."""
    world.other_records = [_without_figures(body) for body in world.records]


# When


@when(parsers.parse('"{step}" runs on GitHub'))
def runs_on_github(world: World, step: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """One step run by the pipeline."""
    _, github = _run(world, step, ON_GITHUB, monkeypatch)
    world.records = [_last_record(github)]


@when(parsers.parse('"{step}" runs on GitHub in a public repository'))
def runs_in_public(world: World, step: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """One step run by the pipeline, which keeps no transcript there."""
    place = RunPlace(ran_on="github", run_url=RUN_URL, keep_transcript=False)
    _, github = _run(world, step, place, monkeypatch)
    world.records = [_last_record(github)]


@when(parsers.parse('"{step}" runs on the owner\'s computer'))
def runs_locally(world: World, step: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """One step run by hand."""
    _, github = _run(world, step, RunPlace(), monkeypatch)
    world.records = [_last_record(github)]


@when(parsers.parse('"{step}" runs on GitHub and on the owner\'s computer'))
def runs_in_both_places(world: World, step: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """The same run in each place."""
    for place in (ON_GITHUB, RunPlace()):
        _, github = _run(world, step, place, monkeypatch)
        world.records.append(_last_record(github))


@when(
    parsers.parse(
        "a run record is written for {seconds:d} seconds, no turns and no cost",
    )
)
def written_for_time(world: World, seconds: int) -> None:
    """A record whose only figure is its time."""
    world.records = [_record(world, _usage(seconds=seconds, turns=None, cost=0.0))]


@when(parsers.parse("a run record is written for {seconds:d} seconds, {turns:d} turns and no cost"))
def written_for_turns(world: World, seconds: int, turns: int) -> None:
    """A record with a time and turns."""
    world.records = [_record(world, _usage(seconds=seconds, turns=turns, cost=0.0))]


@when(
    parsers.parse(
        "a run record is written for {seconds:d} seconds, {turns:d} turns and a cost of {cost}"
    )
)
def written_for_cost(world: World, seconds: int, turns: int, cost: str) -> None:
    """A record with all three figures."""
    world.records = [_record(world, _usage(seconds=seconds, turns=turns, cost=float(cost)))]


@when(parsers.parse("a run record is written where {case}"))
def written_for_case(world: World, case: str) -> None:
    """A record for one of the named cases."""
    world.records = [_record(world, CASES[case])]


@when("it creates issues 41 and 42")
def creates_issues(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the interview and keep the record posted on each issue."""
    _fixed_times(monkeypatch, "interactive_step", world.seconds)
    reports = (
        []
        if world.session_cost is None
        else [report("claude-opus-x", tokens=ALL_KINDS, usd=world.session_cost)]
    )
    _, team, _ = _interview(world.project.root, _sends(*reports), issues=(41, 42))
    world.posted = dict(team.posted)


@when("the harness marks page rows as built")
def marks_rows(world: World) -> None:
    """The page status step on a PR with no pages to change."""
    github = FakeGitHub()
    run_page_status(
        PrContext(world.project, github, APPROVERS, TRUSTED), 7, Outcome(), round_number=1
    )
    world.records = [_last_record(github)]


@when("the review step is started")
def review_started(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Start a step that stops before the team runs."""
    _, github = _run(world, "review", RunPlace(), monkeypatch)
    world.records = [_last_record(github)]


def _metrics_and_export(
    world: World, bodies: list[str], folder: Path
) -> tuple[list[dict[str, str]], list[dict[str, object]], int]:
    """The weekly rows, the export lines and the count of skipped records for one merged PR."""
    github = FakeGitHub()
    for body in bodies:
        github.post_as(BOT, body)
    pr = PrRecord(
        number=7, title="t", state="merged", labels=("owner:ai",), created_at=OPENED,
        merged_at="2026-12-01T12:00:00Z", additions=1, deletions=1,
        comments=tuple(github.stored), commit_dates=(), first_commit_checks=(), spec_text=None,
    )  # fmt: skip

    class Source:
        """The one PR."""

        def metric_prs(self) -> list[PrRecord]:
            """The PR."""
            return [pr]

        def escaped_defect_bodies(self) -> list[str]:
            """No escaped defects."""
            return []

    out = folder / "prs.csv"
    run_metrics(Source(), project=world.project, approvers=APPROVERS, trusted=TRUSTED, out=out)
    lines, skipped = pr_export(
        pr, project="example", approvers=APPROVERS, trusted=TRUSTED, outcome=Outcome()
    )
    return [{"csv": out.read_text(encoding="utf-8")}], lines, skipped


@when("the weekly metrics and the export run over each")
def both_outputs(world: World, tmp_path: Path) -> None:
    """Run both readers once with the figures and once without."""
    for bodies in (world.records, world.other_records):
        world.outputs.append(_metrics_and_export(world, bodies, tmp_path))


@when(parsers.parse('"{step}" is started again on each'))
def started_again(world: World, step: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Start the step once over each set of records."""
    world.result, world.seconds = _result("success", 16, 0.2612), 42
    for bodies in (world.records, world.other_records):
        github = FakeGitHub()
        for body in bodies:
            github.post_as(BOT, body)
        world.runs.append(_run(world, step, RunPlace(), monkeypatch, github))


# Then


@then(parsers.parse('the first line is "{line}"'))
def first_line_is(world: World, line: str) -> None:
    """The visible line, exactly."""
    assert _first_line(world.records[0]) == line


@then(parsers.parse('the first line holds "{text}" and then the link to the run'))
def first_line_then_link(world: World, text: str) -> None:
    """The figures sit after the outcome and before the link."""
    assert f", {text} Ran on GitHub: {RUN_URL}." in _first_line(world.records[0])


@then(parsers.parse('both first lines hold "{text}"'))
def both_hold(world: World, text: str) -> None:
    """The same figures text in both places."""
    assert len(world.records) == 2
    for body in world.records:
        assert f", {text}" in _first_line(body)


@then(parsers.parse('the record on issue {number:d} has the first line "{line}"'))
def issue_first_line(world: World, number: int, line: str) -> None:
    """The visible line of one issue's record."""
    assert _first_line(world.posted[number]) == line


@then(parsers.parse('a run record for 42 seconds, 16 turns and a cost of 0.2612 shows "{figures}"'))
def a_team_record_shows(world: World, figures: str) -> None:
    """A record of a run that did use Claude has the figures."""
    assert _first_line(_record(world, _usage())).endswith(f"ok. {figures}.")


@then(parsers.parse('the hidden part holds the usage "{usage}"'))
def hidden_part(world: World, usage: str) -> None:
    """The whole hidden line, character for character."""
    assert world.records[0].split("\n")[1] == (
        "<!-- harness-run v1 project=example role=lead-engineer step=review round=1 harness=h "
        f"vidhi={vidhi_version()} rules=none head=abc ran_by=unknown {usage} outcome=ok -->"
    )


@then("both give the same rows and the same export lines")
def same_outputs(world: World) -> None:
    """The figures change no result. The export keeps each comment's fields only."""
    with_figures, without = world.outputs
    assert with_figures == without


@then(parsers.parse("each export skips {count:d} malformed record"))
def skips(world: World, count: int) -> None:
    """The damaged record is reported both times."""
    assert [skipped for _, _, skipped in world.outputs] == [count, count]


@then("reading each gives the same records")
def same_records(world: World) -> None:
    """Gates, approvals, the pipeline and the checks all start from these records."""
    read = []
    for bodies in (world.records, world.other_records):
        github = FakeGitHub()
        for body in bodies:
            github.post_as(BOT, body)
        read.append(read_run_records(github.stored, project="example", trusted=TRUSTED))
    assert len(read[0]) == len(world.records)
    assert read[0] == read[1]


@then(parsers.parse("both new records have round {number:d}"))
def same_round(world: World, number: int) -> None:
    """The earlier record was counted both times."""
    for _, github in world.runs:
        newest = read_run_records(github.stored, project="example", trusted=TRUSTED)[-1]
        assert newest.fields["round"] == number


@then(parsers.parse('both are refused the same way and labelled "{label}"'))
def same_refusal(world: World, label: str) -> None:
    """The fix limit counts the earlier rounds both times."""
    (first, first_github), (second, second_github) = world.runs
    assert (first.code, first.stderr) == (second.code, second.stderr)
    assert first.code != 0
    assert label in first_github.labels
    assert label in second_github.labels


@then("version 0.2.0's pattern for a whole record matches the record")
def old_pattern(world: World) -> None:
    """An older version still reads the record."""
    assert OLD_WHOLE_RECORD.fullmatch(world.records[0])
