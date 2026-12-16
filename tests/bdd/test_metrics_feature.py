"""Step definitions for features/metrics.feature (spec 002 AC32 to AC35). The Given steps are
shared with the export feature, in source_steps.py."""

import csv
import re

import httpx
import pytest
from pytest_bdd import parsers, scenarios, then, when

from tests.bdd.source_steps import EXISTING, out_of, project_of
from tests.fakes import BOT, FakeSource
from vidhi.adapters.github_rest import GitHubClient
from vidhi.adapters.metrics_source import GitHubMetricsSource
from vidhi.cli.metrics import main
from vidhi.services.metrics import run_metrics

scenarios("metrics.feature")

PAIRS = re.compile(r'(\w+) "([^"]*)"')


# When


def _trusted(owner: str) -> frozenset[str]:
    """The accounts whose markers count: the project's agent App, GitHub Actions and the owner."""
    return frozenset({BOT, "github-actions[bot]", owner})


@when("the metrics run")
def metrics_run(source: FakeSource, state: dict[str, object]) -> None:
    """Run the metrics on the fake source and keep the exit code and output."""
    owner = state["owner"]
    assert isinstance(owner, str)
    outcome = run_metrics(
        source,
        project=project_of(state),
        approvers=frozenset({owner}),
        trusted=_trusted(owner),
        out=out_of(state),
    )
    state["exit"], state["stdout"], state["stderr"] = outcome.code, outcome.stdout, outcome.stderr


@when("the metrics run against GitHub")
def metrics_run_github(state: dict[str, object]) -> None:
    """Run the metrics through a real GitHubClient on the scenario's fake GitHub."""
    handler = state["handler"]
    client = GitHubClient(
        token="t",
        repository="acme/example",
        transport=httpx.MockTransport(handler),  # type: ignore[arg-type]
    )
    owner = state["owner"]
    assert isinstance(owner, str)
    outcome = run_metrics(
        GitHubMetricsSource(client),
        project=project_of(state),
        approvers=frozenset({owner}),
        trusted=_trusted(owner),
        out=out_of(state),
    )
    state["exit"], state["stdout"], state["stderr"] = outcome.code, outcome.stdout, outcome.stderr


@when("the metrics command runs")
def metrics_command(
    state: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Run the harness-metrics entry point, which reads its setup from the environment."""
    # The command reads options, so give it none instead of pytest's.
    monkeypatch.setattr("sys.argv", ["harness-metrics"])
    with pytest.raises(SystemExit) as stopped:
        main()
    state["exit"] = stopped.value.code
    captured = capsys.readouterr()
    state["stdout"], state["stderr"] = captured.out, captured.err


# Then


def _rows(state: dict[str, object]) -> list[dict[str, str]]:
    """Every row of the metrics file, after checking the run succeeded."""
    assert state["exit"] == 0, state.get("stderr")
    with out_of(state).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _row(state: dict[str, object], number: int) -> dict[str, str]:
    """The row of one PR."""
    for row in _rows(state):
        if row["number"] == str(number):
            return row
    raise AssertionError(f"no row {number}")


@then(parsers.re(r'row (?P<number>\d+) has (?P<pairs>\w+ ".*)$'), converters={"number": int})
def row_has(state: dict[str, object], number: int, pairs: str) -> None:
    """The row holds each `column "value"` pair the step lists."""
    expected = dict(PAIRS.findall(pairs))
    assert expected, f'no column "value" pairs in: {pairs}'
    row = _row(state, number)
    assert {name: row[name] for name in expected} == expected


@then(parsers.parse("row {number:d} has title '{title}'"))
def row_title(state: dict[str, object], number: int, title: str) -> None:
    """The row's title, read back from the CSV."""
    assert _row(state, number)["title"] == title


@then(parsers.parse("the rows are PRs {a:d}, {b:d}, {c:d}"))
def rows_sorted(state: dict[str, object], a: int, b: int, c: int) -> None:
    """The rows come in PR number order."""
    assert [row["number"] for row in _rows(state)] == [str(a), str(b), str(c)]


@then(parsers.parse("the file has {count:d} rows"))
def row_count(state: dict[str, object], count: int) -> None:
    """The file has this many rows and starts with the header."""
    assert len(_rows(state)) == count
    assert out_of(state).read_text(encoding="utf-8").startswith("number,title,state,owner,")


@then(parsers.parse('the run lists finding kind "{rule}" on {count:d} PRs'))
def lists_kind(state: dict[str, object], rule: str, count: int) -> None:
    """The run lists the finding kind with its PR count."""
    assert f"{rule}: {count} PRs" in str(state["stdout"])


@then(parsers.parse('the run does not list finding kind "{rule}"'))
def not_listed(state: dict[str, object], rule: str) -> None:
    """The run does not list the finding kind."""
    assert f"{rule}:" not in str(state["stdout"])


@then(parsers.parse('it exits with code {code:d} and says "{text}"'))
def exits_with(state: dict[str, object], code: int, text: str) -> None:
    """The run exits with this code and says why on stderr."""
    assert state["exit"] == code
    assert text in str(state["stderr"])


@then("the metrics file is unchanged")
def unchanged(state: dict[str, object]) -> None:
    """The earlier metrics file is still there, untouched."""
    assert out_of(state).read_text(encoding="utf-8") == EXISTING
