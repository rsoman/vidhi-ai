"""Given steps shared by the metrics and export features (spec 002 AC32 to AC35, AC45): a fake
metrics source built up PR by PR, or a fake GitHub behind a real GitHubClient.

Moved here from test_metrics_feature.py; tests/bdd/conftest.py imports them so both features
see them.
"""

import re
from pathlib import Path

import httpx
import pytest
from pytest_bdd import given, parsers

from tests.fakes import OPENED, FakeSource
from vidhi.core.ledger import Finding, Ledger
from vidhi.core.project import Project, load_project

# The text of a metrics or export file that a failed run must leave as it was.
EXISTING = "number,title\n1,old row\n"


@pytest.fixture
def state() -> dict[str, object]:
    """Values one scenario's steps share: the project, the owner, file paths, results."""
    return {}


@given(parsers.parse('the example project with owner "{owner}"'), target_fixture="source")
def example_project_with_owner(
    example_repo: Path, owner: str, state: dict[str, object], monkeypatch: pytest.MonkeyPatch
) -> FakeSource:
    """The example project, run from its folder with the owner, a token and the agent
    App's slug set; returns an empty fake source for the Given steps to fill."""
    monkeypatch.chdir(example_repo)
    monkeypatch.setenv("HARNESS_OWNER", owner)
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    state["project"] = load_project(example_repo)
    state["owner"] = owner
    state["out"] = example_repo / ".harness" / "metrics" / "prs.csv"
    state["export"] = example_repo / ".harness" / "metrics" / "export.jsonl"
    return FakeSource()


def project_of(state: dict[str, object]) -> Project:
    """The scenario's project settings."""
    project = state["project"]
    assert isinstance(project, Project)
    return project


def out_of(state: dict[str, object]) -> Path:
    """Where this scenario's metrics file is written."""
    out = state["out"]
    assert isinstance(out, Path)
    return out


# Given: pull requests


@given(parsers.parse("PR {number:d}"))
def plain_pr(source: FakeSource, number: int) -> None:
    """A plain open PR with no comments."""
    source.pr(number)


@given(parsers.parse("PRs {a:d}, {b:d} and {c:d}"))
def three_prs(source: FakeSource, a: int, b: int, c: int) -> None:
    """Three plain open PRs, added in the order given."""
    for number in (a, b, c):
        source.pr(number)


@given(parsers.parse('PR {number:d} labelled "{label}"'))
def labelled(source: FakeSource, number: int, label: str) -> None:
    """Add a label to the PR."""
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
    """A merged PR with an owner label, its open and merge times and its size."""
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
    """A PR closed without merging."""
    source.update(number, state="closed")


@given(parsers.parse("PR {number:d} titled '{title}'"))
def titled(source: FakeSource, number: int, title: str) -> None:
    """Give the PR a title."""
    source.update(number, title=title)


@given(parsers.parse("PR {number:d} changes a spec listing AC1 to AC{last:d}"))
def spec_with_acs(source: FakeSource, number: int, last: int) -> None:
    """The PR's spec lists AC1 to ACn, and mentions some again in prose (not new ACs)."""
    lines = ["# Spec", "", "## Acceptance criteria", ""]
    lines += [f"- **AC{n}** The owner can do thing {n}." for n in range(1, last + 1)]
    lines += ["", "Covered by AC1 and AC2 again (a mention, not a new criterion)."]
    source.update(number, spec_text="\n".join(lines))


@given(parsers.parse('the first commit of PR {number:d} has checks "{conclusions}"'))
def first_commit_checks(source: FakeSource, number: int, conclusions: str) -> None:
    """The check conclusions on the PR's first commit."""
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
    """Commits before and after the first review summary, which is posted between them."""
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
    """A review, QA or test-review summary marker for this project, by the given author."""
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
    """A summary marker that names another project."""
    source.comment(number, f"<!-- harness-{kind} v1 project={other} {fields} -->", author)


@given(
    parsers.re(r'PR (?P<number>\d+) has a run record "(?P<fields>[^"]+)"$'),
    converters={"number": int},
)
def run_record(source: FakeSource, number: int, fields: str) -> None:
    """A run record by the agent App, shaped as harness-step posts it."""
    # The shape harness-step posts: one summary line, then the marker (vidhi.core.run_record).
    source.comment(number, f"Run record: test.\n<!-- harness-run v1 project=example {fields} -->")


@given(
    parsers.re(r'PR (?P<number>\d+) has a run record "(?P<fields>[^"]+)" by "(?P<author>[^"]+)"$'),
    converters={"number": int},
)
def run_record_by(source: FakeSource, number: int, fields: str, author: str) -> None:
    """A run record marker, alone in its comment, by the given author."""
    source.comment(number, f"<!-- harness-run v1 project=example {fields} -->", author)


def _finding(finding_id: str, rule: str) -> Finding:
    """A blocking review finding with the given id and rule."""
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
    """Add a finding to the PR's ledger and move it through the given statuses."""
    source.pr(number)
    ledger = source.ledgers.get(number, Ledger()).add(_finding(finding_id, rule))
    for status in moves:
        ledger = ledger.move(finding_id, status)
    source.ledgers[number] = ledger


@given(parsers.parse('PR {number:d} has finding "{finding_id}" moved through "{moves}"'))
def finding_moved(source: FakeSource, number: int, finding_id: str, moves: str) -> None:
    """A finding moved through the listed statuses."""
    _add_finding(source, number, finding_id, "B1", moves.split(", "))


@given(parsers.parse('PR {number:d} has finding "{finding_id}" left open'))
def finding_open(source: FakeSource, number: int, finding_id: str) -> None:
    """A finding that was never moved."""
    _add_finding(source, number, finding_id, "B1", [])


@given(parsers.parse('PRs {a:d}, {b:d} and {c:d} each have a finding citing "{rule}"'))
def finding_on_three(source: FakeSource, a: int, b: int, c: int, rule: str) -> None:
    """Each of three PRs gets one more finding citing the rule."""
    for number in (a, b, c):
        _next_finding(source, number, rule)


@given(parsers.parse('PRs {a:d} and {b:d} each have a finding citing "{rule}"'))
def finding_on_two(source: FakeSource, a: int, b: int, rule: str) -> None:
    """Each of two PRs gets one more finding citing the rule."""
    for number in (a, b):
        _next_finding(source, number, rule)


def _next_finding(source: FakeSource, number: int, rule: str) -> None:
    """Add the PR's next finding (R1, R2...) citing the rule, left open."""
    count = len(source.ledgers.get(number, Ledger()).findings)
    _add_finding(source, number, f"R{count + 1}", rule, [])


@given(parsers.parse('"{author}" commented "{body}" on PR {number:d}'))
def commented(source: FakeSource, author: str, body: str, number: int) -> None:
    """A comment on the PR by the given author."""
    source.comment(number, body, author)


@given(parsers.parse('an issue labelled "escaped-defect" says "{body}"'))
def escaped_issue(source: FakeSource, body: str) -> None:
    """An issue labelled escaped-defect with the given body."""
    source.escaped.append(body)


# Given: the file and the environment


@given("an existing metrics file")
def existing_file(state: dict[str, object]) -> None:
    """A metrics file from an earlier run, which a failed run must leave as it is."""
    out = out_of(state)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(EXISTING, encoding="utf-8")


@given("no GITHUB_TOKEN is set")
def no_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """Neither token name is set: GH_TOKEN would also do (vidhi.services.run_step.client_for)."""
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)


@given("VIDHI_AGENT_SLUG is not set")
def no_slug(monkeypatch: pytest.MonkeyPatch) -> None:
    """The agent App's slug is missing, so its records could not be told from anyone's."""
    monkeypatch.delenv("VIDHI_AGENT_SLUG", raising=False)


@given("HARNESS_OWNER is not set")
def no_owner(monkeypatch: pytest.MonkeyPatch) -> None:
    """The owner's login is not set."""
    monkeypatch.delenv("HARNESS_OWNER", raising=False)


@given(parsers.parse("GitHub answers {status:d}"))
def github_refuses(state: dict[str, object], status: int) -> None:
    """Every request to GitHub gets this status."""
    state["handler"] = lambda request: httpx.Response(status, json={})


@given(parsers.parse("GitHub answers {status:d} with rate limit headers"))
def github_limits(state: dict[str, object], status: int) -> None:
    """Every request to GitHub is refused with this status and rate limit headers."""
    headers = {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1765000000"}
    state["handler"] = lambda request: httpx.Response(status, headers=headers, json={})


@given(parsers.parse("GitHub has {count:d} pull requests"))
def github_has(state: dict[str, object], count: int) -> None:
    """A fake GitHub with this many plain open PRs."""
    state["handler"] = FakeApi(count)


class FakeApi:
    """Answers the REST calls the metrics make, for `count` plain open PRs."""

    def __init__(self, count: int) -> None:
        """Answer for count PRs."""
        self.count = count

    def __call__(self, request: httpx.Request) -> httpx.Response:
        """Answer one request: the PR list page by page, a PR's size, else empty lists."""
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
        """One PR as GitHub lists it."""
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
