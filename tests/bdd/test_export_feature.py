"""Step definitions for features/export.feature (spec 002 AC45). The Given steps that build PRs,
run records and findings are shared with the metrics feature, in source_steps.py."""

import json
from pathlib import Path
from urllib.parse import unquote

import httpx
import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.bdd.source_steps import EXISTING, project_of
from tests.fakes import BOT, FakeSource
from vidhi.adapters.github_rest import GitHubClient
from vidhi.adapters.metrics_source import GitHubMetricsSource
from vidhi.services.export import run_export

scenarios("export.feature")


def _trusted(owner: str) -> frozenset[str]:
    """The accounts whose records count: the project's agent App, GitHub Actions and the owner."""
    return frozenset({BOT, "github-actions[bot]", owner})


def _export_path(state: dict[str, object]) -> Path:
    """Where this test's export file is written."""
    path = state["export"]
    assert isinstance(path, Path)
    return path


@given(parsers.parse("PR {number:d} has a broken ledger"))
def broken_ledger(source: FakeSource, number: int) -> None:
    """A ledger comment by the agent App whose JSON block does not parse."""
    source.comment(number, "<!-- harness-ledger v1 project=example -->\n```json\n[{,]\n```")


@given("an existing export file")
def existing_export(state: dict[str, object]) -> None:
    """An export from an earlier run, which a failed run must leave as it is."""
    path = _export_path(state)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(EXISTING, encoding="utf-8")


def _finish(state: dict[str, object], code: int, capsys: pytest.CaptureFixture[str]) -> None:
    """Keep the exit code and what the export printed."""
    captured = capsys.readouterr()
    state["exit"], state["stdout"], state["stderr"] = code, captured.out, captured.err


@when("the export runs")
def export_runs(
    source: FakeSource, state: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    """Run the export on the fake source."""
    owner = str(state["owner"])
    code = run_export(
        source,
        project=project_of(state),
        approvers=frozenset({owner}),
        trusted=_trusted(owner),
        out=_export_path(state),
    )
    _finish(state, code, capsys)


@when("the export runs against GitHub")
def export_runs_github(state: dict[str, object], capsys: pytest.CaptureFixture[str]) -> None:
    """Run the export through a real GitHubClient on a fake GitHub, noting every request."""
    handler = state["handler"]
    methods: list[str] = []

    def recording(request: httpx.Request) -> httpx.Response:
        """Note the request's method, then answer as the scenario's fake GitHub does."""
        methods.append(request.method)
        return handler(request)  # type: ignore[operator]

    state["methods"] = methods
    client = GitHubClient(
        token="t", repository="acme/example", transport=httpx.MockTransport(recording)
    )
    owner = str(state["owner"])
    code = run_export(
        GitHubMetricsSource(client),
        project=project_of(state),
        approvers=frozenset({owner}),
        trusted=_trusted(owner),
        out=_export_path(state),
    )
    _finish(state, code, capsys)


def _lines(state: dict[str, object]) -> list[dict[str, object]]:
    """Every line of the export file, parsed, after checking the run succeeded."""
    assert state["exit"] == 0, state.get("stderr")
    text = _export_path(state).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def _of_kind(state: dict[str, object], kind: str) -> list[dict[str, object]]:
    """The lines of one kind: "run" or "finding"."""
    return [line for line in _lines(state) if line["kind"] == kind]


@then(parsers.parse("the export has {runs:d} run lines and {findings:d} finding lines"))
def line_counts(state: dict[str, object], runs: int, findings: int) -> None:
    """How many lines of each kind the file holds, and that there are no others."""
    lines = _lines(state)
    assert (len(_of_kind(state, "run")), len(_of_kind(state, "finding"))) == (runs, findings)
    assert len(lines) == runs + findings


@then(parsers.parse('every line names project "{project}" and PR {number:d}'))
def every_line_names(state: dict[str, object], project: str, number: int) -> None:
    """Each line says which project and PR it came from."""
    assert all((line["project"], line["pr"]) == (project, number) for line in _lines(state))


@then(parsers.parse("no line names PR {number:d}"))
def no_line_names(state: dict[str, object], number: int) -> None:
    """A PR without records adds nothing."""
    assert all(line["pr"] != number for line in _lines(state))


@then(parsers.parse('the run line has role "{role}", step "{step}", outcome "{outcome}"'))
def run_line_fields(state: dict[str, object], role: str, step: str, outcome: str) -> None:
    """The run line holds the record's fields."""
    (line,) = _of_kind(state, "run")
    fields = line["fields"]
    assert isinstance(fields, dict)
    assert (fields["role"], fields["step"], fields["outcome"]) == (role, step, outcome)


@then(parsers.parse('the run line has models "{models}" and prompt "{prompt}"'))
def run_line_decoded(state: dict[str, object], models: str, prompt: str) -> None:
    """Values the record percent-encodes are read back decoded, so evals need no decoding."""
    (line,) = _of_kind(state, "run")
    fields = line["fields"]
    assert isinstance(fields, dict)
    assert (fields["models"], fields["prompt"]) == (models, prompt)
    assert fields["command"] == unquote("claude%20-p%20%27%2Fvidhi%3Aimplement%2012%27")


@then(parsers.parse('finding "{finding_id}" has judgements "{judgements}"'))
def finding_judgements(state: dict[str, object], finding_id: str, judgements: str) -> None:
    """The owner's judgements on one finding, in the order they were made."""
    (line,) = [f for f in _of_kind(state, "finding") if f["id"] == finding_id]
    assert line["judgements"] == judgements.split(", ")


@then(parsers.re(r"the export says it skipped (?P<count>\d+) malformed records?$"))
def says_skipped(state: dict[str, object], count: str) -> None:
    """The run reports how many records it could not read."""
    assert f"Skipped {count} malformed record" in str(state["stdout"])


@then("every request to GitHub was a read")
def only_reads(state: dict[str, object]) -> None:
    """The export never writes to GitHub."""
    methods = state["methods"]
    assert isinstance(methods, list)
    assert methods and set(methods) == {"GET"}


@then(parsers.parse('the export exits with code {code:d} and says "{text}"'))
def export_exits(state: dict[str, object], code: int, text: str) -> None:
    """A failed export exits non-zero and says why."""
    assert state["exit"] == code
    assert text in str(state["stderr"])


@then("the export file is unchanged")
def export_unchanged(state: dict[str, object]) -> None:
    """The earlier export is still there, untouched."""
    assert _export_path(state).read_text(encoding="utf-8") == EXISTING
