"""Step definitions for features/metrics.feature (spec 002 AC32 to AC35)."""

import csv
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

import httpx
import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.fakes import BOT
from vidhi.github import Comment, GitHubClient
from vidhi.ledger import Finding, Ledger
from vidhi.metrics import PrRecord, main, run_metrics
from vidhi.metricsource import GitHubMetricsSource
from vidhi.project import Project, load_project

scenarios("metrics.feature")

OPENED = "2026-12-01T10:00:00Z"
PAIRS = re.compile(r'(\w+) "([^"]*)"')
EXISTING = "number,title\n1,old row\n"


@dataclass
class FakeSource:
    """The PRs and issues the metrics read, built up by the Given steps."""

    prs: dict[int, PrRecord] = field(default_factory=dict[int, PrRecord])
    ledgers: dict[int, Ledger] = field(default_factory=dict[int, Ledger])
    escaped: list[str] = field(default_factory=list[str])
    clock: int = 0

    def pr(self, number: int) -> PrRecord:
        if number not in self.prs:
            self.prs[number] = PrRecord(
                number=number,
                title=f"PR {number}",
                state="open",
                labels=(),
                created_at=OPENED,
                merged_at=None,
                additions=0,
                deletions=0,
                comments=(),
                commit_dates=(),
                first_commit_checks=(),
                spec_text=None,
            )
        return self.prs[number]

    def update(self, number: int, **changes: object) -> None:
        self.prs[number] = replace(self.pr(number), **changes)  # type: ignore[arg-type]

    def comment(self, number: int, body: str, author: str = BOT, at: str | None = None) -> None:
        self.clock += 1
        when = at or f"2026-12-01T11:{self.clock:02d}:00Z"
        pr = self.pr(number)
        new = Comment(id=self.clock, body=body, author=author, created_at=when)
        self.update(number, comments=(*pr.comments, new))

    def metric_prs(self) -> list[PrRecord]:
        records = dict(self.prs)
        for number, ledger in self.ledgers.items():
            body = ledger.to_comment("example")
            ledger_comment = Comment(id=999, body=body, author=BOT, created_at=OPENED)
            pr = records[number]
            records[number] = replace(pr, comments=(*pr.comments, ledger_comment))
        return list(records.values())

    def escaped_defect_bodies(self) -> list[str]:
        return list(self.escaped)


@pytest.fixture
def state() -> dict[str, object]:
    return {}


@given(parsers.parse('the example project with owner "{owner}"'), target_fixture="source")
def example_project(
    example_repo: Path, owner: str, state: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> FakeSource:
    monkeypatch.chdir(example_repo)
    monkeypatch.setenv("HARNESS_OWNER", owner)
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    state["project"] = load_project(example_repo)
    state["owner"] = owner
    state["out"] = example_repo / ".harness" / "metrics" / "prs.csv"
    return FakeSource()


def _project(state: dict[str, object]) -> Project:
    project = state["project"]
    assert isinstance(project, Project)
    return project


def _out(state: dict[str, object]) -> Path:
    out = state["out"]
    assert isinstance(out, Path)
    return out


# Given: pull requests


@given(parsers.parse("PR {number:d}"))
def plain_pr(source: FakeSource, number: int) -> None:
    source.pr(number)


@given(parsers.parse("PRs {a:d}, {b:d} and {c:d}"))
def three_prs(source: FakeSource, a: int, b: int, c: int) -> None:
    for number in (a, b, c):
        source.pr(number)


@given(parsers.parse('PR {number:d} labelled "{label}"'))
def labelled(source: FakeSource, number: int, label: str) -> None:
    source.update(number, labels=(*source.pr(number).labels, label))


@given(
    parsers.parse(
        'PR {number:d} labelled "{label}" opened "{opened}" and merged "{merged}" '
        "with {added:d} additions and {deleted:d} deletions"
    )
)
def merged_pr(
    source: FakeSource, number: int, label: str, opened: str, merged: str, added: int, deleted: int
) -> None:
    source.update(
        number,
        labels=(label,),
        state="merged",
        created_at=opened,
        merged_at=merged,
        additions=added,
        deletions=deleted,
    )


@given(parsers.parse("PR {number:d} was closed without merging"))
def closed_pr(source: FakeSource, number: int) -> None:
    source.update(number, state="closed")


@given(parsers.parse("PR {number:d} titled '{title}'"))
def titled(source: FakeSource, number: int, title: str) -> None:
    source.update(number, title=title)


@given(parsers.parse("PR {number:d} changes a spec listing AC1 to AC{last:d}"))
def spec_with_acs(source: FakeSource, number: int, last: int) -> None:
    lines = ["# Spec", "", "## Acceptance criteria", ""]
    lines += [f"- **AC{n}** The owner can do thing {n}." for n in range(1, last + 1)]
    lines += ["", "Covered by AC1 and AC2 again (a mention, not a new criterion)."]
    source.update(number, spec_text="\n".join(lines))


@given(parsers.parse('the first commit of PR {number:d} has checks "{conclusions}"'))
def first_commit_checks(source: FakeSource, number: int, conclusions: str) -> None:
    source.update(
        number,
        commit_dates=(OPENED,),
        first_commit_checks=tuple(conclusions.split(", ")),
    )


@given(
    parsers.parse(
        "PR {number:d} has {before:d} commits before the first review summary and {after:d} after"
    )
)
def commits_around_review(source: FakeSource, number: int, before: int, after: int) -> None:
    dates = [f"2026-12-01T10:{10 * i:02d}:00Z" for i in range(before)]
    dates += [f"2026-12-01T12:{10 * (i + 1):02d}:00Z" for i in range(after)]
    source.update(number, commit_dates=tuple(dates))
    marker = "<!-- harness-review v1 project=example blocking=1 nonblocking=0 -->"
    source.comment(number, marker, at="2026-12-01T12:00:00Z")


# Given: comments, run records, findings


@given(
    parsers.re(
        r'PR (?P<number>\d+) has a "(?P<kind>[a-z-]+)" summary "(?P<fields>[^"]+)" '
        r'by "(?P<author>[^"]+)"$'
    ),
    converters={"number": int},
)
def summary(source: FakeSource, number: int, kind: str, fields: str, author: str) -> None:
    source.comment(number, f"Summary\n<!-- harness-{kind} v1 project=example {fields} -->", author)


@given(
    parsers.re(
        r'PR (?P<number>\d+) has a "(?P<kind>[a-z-]+)" summary "(?P<fields>[^"]+)" '
        r'by "(?P<author>[^"]+)" for project "(?P<other>[^"]+)"$'
    ),
    converters={"number": int},
)
def summary_other(
    source: FakeSource, number: int, kind: str, fields: str, author: str, other: str
) -> None:
    source.comment(number, f"<!-- harness-{kind} v1 project={other} {fields} -->", author)


@given(
    parsers.re(r'PR (?P<number>\d+) has a run record "(?P<fields>[^"]+)"$'),
    converters={"number": int},
)
def run_record(source: FakeSource, number: int, fields: str) -> None:
    source.comment(number, f"Run record\n<!-- harness-run v1 project=example {fields} -->")


@given(
    parsers.re(r'PR (?P<number>\d+) has a run record "(?P<fields>[^"]+)" by "(?P<author>[^"]+)"$'),
    converters={"number": int},
)
def run_record_by(source: FakeSource, number: int, fields: str, author: str) -> None:
    source.comment(number, f"<!-- harness-run v1 project=example {fields} -->", author)


def _finding(finding_id: str, rule: str) -> Finding:
    return Finding(
        id=finding_id,
        step="review",
        round=1,
        blocking=True,
        confidence="high",
        rule=rule,
        file=None,
        line_start=None,
        line_end=None,
        evidence="seen in the diff",
    )


def _add_finding(source: FakeSource, number: int, finding_id: str, rule: str, moves: list[str]):
    source.pr(number)
    ledger = source.ledgers.get(number, Ledger()).add(_finding(finding_id, rule))
    for status in moves:
        ledger = ledger.move(finding_id, status)
    source.ledgers[number] = ledger


@given(parsers.parse('PR {number:d} has finding "{finding_id}" moved through "{moves}"'))
def finding_moved(source: FakeSource, number: int, finding_id: str, moves: str) -> None:
    _add_finding(source, number, finding_id, "B1", moves.split(", "))


@given(parsers.parse('PR {number:d} has finding "{finding_id}" left open'))
def finding_open(source: FakeSource, number: int, finding_id: str) -> None:
    _add_finding(source, number, finding_id, "B1", [])


@given(parsers.parse('PRs {a:d}, {b:d} and {c:d} each have a finding citing "{rule}"'))
def finding_on_three(source: FakeSource, a: int, b: int, c: int, rule: str) -> None:
    for number in (a, b, c):
        _next_finding(source, number, rule)


@given(parsers.parse('PRs {a:d} and {b:d} each have a finding citing "{rule}"'))
def finding_on_two(source: FakeSource, a: int, b: int, rule: str) -> None:
    for number in (a, b):
        _next_finding(source, number, rule)


def _next_finding(source: FakeSource, number: int, rule: str) -> None:
    count = len(source.ledgers.get(number, Ledger()).findings)
    _add_finding(source, number, f"R{count + 1}", rule, [])


@given(parsers.parse('"{author}" commented "{body}" on PR {number:d}'))
def commented(source: FakeSource, author: str, body: str, number: int) -> None:
    source.comment(number, body, author)


@given(parsers.parse('an issue labelled "escaped-defect" says "{body}"'))
def escaped_issue(source: FakeSource, body: str) -> None:
    source.escaped.append(body)


# Given: the file and the environment


@given("an existing metrics file")
def existing_file(state: dict[str, object]) -> None:
    out = _out(state)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(EXISTING, encoding="utf-8")


@given("no GITHUB_TOKEN is set")
def no_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neither token name is set: GH_TOKEN would also do (vidhi.step.client_for)."""
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)


@given("VIDHI_AGENT_SLUG is not set")
def no_slug(monkeypatch: pytest.MonkeyPatch) -> None:
    """The agent App's slug is missing, so its records could not be told from anyone's."""
    monkeypatch.delenv("VIDHI_AGENT_SLUG", raising=False)


@given("HARNESS_OWNER is not set")
def no_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HARNESS_OWNER", raising=False)


@given(parsers.parse("GitHub answers {status:d}"))
def github_refuses(state: dict[str, object], status: int) -> None:
    state["handler"] = lambda request: httpx.Response(status, json={})


@given(parsers.parse("GitHub answers {status:d} with rate limit headers"))
def github_limits(state: dict[str, object], status: int) -> None:
    headers = {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1765000000"}
    state["handler"] = lambda request: httpx.Response(status, headers=headers, json={})


@given(parsers.parse("GitHub has {count:d} pull requests"))
def github_has(state: dict[str, object], count: int) -> None:
    state["handler"] = FakeApi(count)


class FakeApi:
    """Answers the REST calls the metrics make, for `count` plain open PRs."""

    def __init__(self, count: int) -> None:
        self.count = count

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/repos/acme/example")
        if path == "/pulls":
            page = int(request.url.params["page"])
            numbers = range((page - 1) * 100 + 1, min(page * 100, self.count) + 1)
            return httpx.Response(200, json=[self._pr(n) for n in numbers])
        if re.fullmatch(r"/pulls/\d+", path):
            return httpx.Response(200, json={"additions": 1, "deletions": 0})
        return httpx.Response(200, json=[])

    @staticmethod
    def _pr(number: int) -> dict[str, object]:
        return {
            "number": number,
            "title": f"PR {number}",
            "state": "open",
            "labels": [],
            "created_at": OPENED,
            "merged_at": None,
            "body": "",
            "head": {"sha": f"sha{number}"},
        }


# When


def _trusted(owner: str) -> frozenset[str]:
    """The accounts whose markers count: the project's agent App, GitHub Actions and the owner."""
    return frozenset({BOT, "github-actions[bot]", owner})


@when("the metrics run")
def metrics_run(
    source: FakeSource, state: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    owner = state["owner"]
    assert isinstance(owner, str)
    state["exit"] = run_metrics(
        source, project=_project(state), owner=owner, trusted=_trusted(owner), out=_out(state)
    )
    captured = capsys.readouterr()
    state["stdout"], state["stderr"] = captured.out, captured.err


@when("the metrics run against GitHub")
def metrics_run_github(state: dict[str, object], capsys: pytest.CaptureFixture[str]) -> None:
    handler = state["handler"]
    client = GitHubClient(
        token="t",
        repository="acme/example",
        transport=httpx.MockTransport(handler),  # type: ignore[arg-type]
    )
    owner = state["owner"]
    assert isinstance(owner, str)
    state["exit"] = run_metrics(
        GitHubMetricsSource(client),
        project=_project(state),
        owner=owner,
        trusted=_trusted(owner),
        out=_out(state),
    )
    captured = capsys.readouterr()
    state["stdout"], state["stderr"] = captured.out, captured.err


@when("the metrics command runs")
def metrics_command(state: dict[str, object], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        main()
    state["exit"] = stopped.value.code
    captured = capsys.readouterr()
    state["stdout"], state["stderr"] = captured.out, captured.err


# Then


def _rows(state: dict[str, object]) -> list[dict[str, str]]:
    assert state["exit"] == 0, state.get("stderr")
    with _out(state).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _row(state: dict[str, object], number: int) -> dict[str, str]:
    for row in _rows(state):
        if row["number"] == str(number):
            return row
    raise AssertionError(f"no row {number}")


@then(parsers.re(r'row (?P<number>\d+) has (?P<pairs>\w+ ".*)$'), converters={"number": int})
def row_has(state: dict[str, object], number: int, pairs: str) -> None:
    expected = dict(PAIRS.findall(pairs))
    assert expected, f'no column "value" pairs in: {pairs}'
    row = _row(state, number)
    assert {name: row[name] for name in expected} == expected


@then(parsers.parse("row {number:d} has title '{title}'"))
def row_title(state: dict[str, object], number: int, title: str) -> None:
    assert _row(state, number)["title"] == title


@then(parsers.parse("the rows are PRs {a:d}, {b:d}, {c:d}"))
def rows_sorted(state: dict[str, object], a: int, b: int, c: int) -> None:
    assert [row["number"] for row in _rows(state)] == [str(a), str(b), str(c)]


@then(parsers.parse("the file has {count:d} rows"))
def row_count(state: dict[str, object], count: int) -> None:
    assert len(_rows(state)) == count
    assert _out(state).read_text(encoding="utf-8").startswith("number,title,state,owner,")


@then(parsers.parse('the run lists finding kind "{rule}" on {count:d} PRs'))
def lists_kind(state: dict[str, object], rule: str, count: int) -> None:
    assert f"{rule}: {count} PRs" in str(state["stdout"])


@then(parsers.parse('the run does not list finding kind "{rule}"'))
def not_listed(state: dict[str, object], rule: str) -> None:
    assert f"{rule}:" not in str(state["stdout"])


@then(parsers.parse('it exits with code {code:d} and says "{text}"'))
def exits_with(state: dict[str, object], code: int, text: str) -> None:
    assert state["exit"] == code
    assert text in str(state["stderr"])


@then("the metrics file is unchanged")
def unchanged(state: dict[str, object]) -> None:
    assert _out(state).read_text(encoding="utf-8") == EXISTING
