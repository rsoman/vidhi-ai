"""The metrics count the questions asked before building (spec 039).

GitHub is a fake: the issue's comments come ready-made on the PR record. The skill texts are read
as files, since they tell the product owner to leave the count.
"""

import json
from pathlib import Path

import httpx
import pytest

from tests.fakes import BOT
from tests.test_metricsource import handler as base_handler
from vidhi.adapters.github_rest import GitHubClient
from vidhi.adapters.metrics_source import GitHubMetricsSource
from vidhi.core.github import Comment
from vidhi.core.outcome import Outcome
from vidhi.core.pr_record import PrRecord
from vidhi.services.export import pr_export
from vidhi.services.metrics import COLUMNS, build_row

ROOT_DIR = Path(__file__).resolve().parent.parent
OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})


def _marker(step: str, count: object, project: str = "example") -> str:
    """The hidden line a step leaves on the issue with its question count."""
    return f"<!-- harness-questions v1 project={project} step={step} count={count} -->"


def _comment(body: str, author: str = BOT, number: int = 1) -> Comment:
    """One comment on the issue."""
    return Comment(id=number, body=body, author=author, created_at="2026-12-01T10:00:00Z")


def _pr(*issue_comments: Comment, issue: int | None = 5) -> PrRecord:
    """A PR that names issue 5, with these comments on the issue."""
    return PrRecord(
        number=7, title="t", state="merged", labels=("owner:ai",),
        created_at="2026-12-01T10:00:00Z", merged_at="2026-12-01T12:00:00Z",
        additions=1, deletions=1, comments=(), commit_dates=(),
        first_commit_checks=(), spec_text=None,
        issue_number=issue, issue_comments=issue_comments,
    )  # fmt: skip


def _row(pr: PrRecord) -> dict[str, str]:
    """The weekly row of the PR."""
    return build_row(pr, project="example", approvers=APPROVERS, trusted=TRUSTED, escaped={})


# AC1 and AC2: each step records its count ---------------------------------------------------------


@pytest.mark.spec039_AC1
def test_the_issue_steps_questions_show_in_the_row() -> None:
    row = _row(_pr(_comment(f"Question 1\n{_marker('issue', 4)}")))
    assert (row["questions_issue"], row["questions_spec"]) == ("4", "")


@pytest.mark.spec039_AC2
def test_the_spec_steps_questions_show_in_the_row() -> None:
    row = _row(_pr(_comment(f"1. ...\n2. ...\n{_marker('spec', 2)}")))
    assert (row["questions_issue"], row["questions_spec"]) == ("", "2")


@pytest.mark.spec039_AC1
@pytest.mark.parametrize("skill", ["issue", "spec"])
def test_the_skill_tells_the_product_owner_to_leave_the_count(skill: str) -> None:
    text = (ROOT_DIR / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    assert "harness-questions v1" in text
    assert f"step={skill}" in text


# AC3: all questions of a step are one round -------------------------------------------------------


@pytest.mark.spec039_AC3
def test_questions_asked_again_later_join_the_same_round() -> None:
    row = _row(
        _pr(
            _comment(_marker("spec", 3), number=1),
            _comment("answers", author=OWNER, number=2),
            _comment(_marker("spec", 2), number=3),
            _comment(_marker("issue", 1), number=4),
        )
    )
    assert (row["questions_issue"], row["questions_spec"]) == ("1", "5")


# AC4 and AC5: nothing asked is 0, not recorded is unknown -----------------------------------------


@pytest.mark.spec039_AC4
def test_a_step_that_asked_nothing_shows_zero() -> None:
    assert _row(_pr(_comment(_marker("spec", 0))))["questions_spec"] == "0"


@pytest.mark.spec039_AC5
def test_a_step_with_no_count_shows_unknown_not_zero() -> None:
    row = _row(_pr(_comment("just a comment")))
    assert (row["questions_issue"], row["questions_spec"]) == ("", "")


@pytest.mark.spec039_AC5
def test_a_pr_that_names_no_issue_shows_unknown() -> None:
    row = _row(_pr(issue=None))
    assert (row["questions_issue"], row["questions_spec"]) == ("", "")


@pytest.mark.spec039_AC5
@pytest.mark.parametrize(
    "marker",
    [
        _marker("spec", "many"),
        _marker("spec", -1),
        _marker("design", 3),
        _marker("spec", 3, project="another"),
    ],
)
def test_a_count_that_cannot_be_read_is_never_guessed(marker: str) -> None:
    assert _row(_pr(_comment(marker)))["questions_spec"] == ""


@pytest.mark.spec039_AC5
def test_a_count_from_an_untrusted_account_is_ignored() -> None:
    assert _row(_pr(_comment(_marker("spec", 9), author="stranger")))["questions_spec"] == ""


# AC6: a split interview counts once, on the first issue -------------------------------------------


@pytest.mark.spec039_AC6
def test_the_issue_skill_puts_the_interview_count_on_the_first_issue_only() -> None:
    text = (ROOT_DIR / "skills" / "issue" / "SKILL.md").read_text(encoding="utf-8")
    assert "first issue" in text


@pytest.mark.spec039_AC6
def test_the_second_issue_of_a_split_shows_unknown_for_the_interview() -> None:
    first = _row(_pr(_comment(_marker("issue", 6)), issue=5))
    second = _row(_pr(issue=6))
    assert (first["questions_issue"], second["questions_issue"]) == ("6", "")


# AC7: the weekly file ---------------------------------------------------------------------------


@pytest.mark.spec039_AC7
def test_the_weekly_file_has_both_columns_next_to_the_fix_rounds() -> None:
    assert "questions_issue" in COLUMNS and "questions_spec" in COLUMNS
    row = _row(_pr(_comment(_marker("issue", 2))))
    assert "fix_rounds" in row and row["questions_issue"] == "2"


def _source(pr_body: str, issue_comments: list[dict[str, object]]) -> GitHubMetricsSource:
    """A metrics source whose PR 1 has this description and whose issue 5 has these comments."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/repos/acme/example")
        if path == "/pulls":
            first = json.loads(base_handler(request).content)[0]
            return httpx.Response(200, json=[{**first, "body": pr_body}])
        if path == "/issues/5":
            return httpx.Response(200, json={})
        if path == "/issues/5/comments":
            return httpx.Response(200, json=issue_comments)
        return base_handler(request)

    client = GitHubClient(
        token="t", repository="acme/example", transport=httpx.MockTransport(handler)
    )
    return GitHubMetricsSource(client)


@pytest.mark.spec039_AC7
@pytest.mark.parametrize("keyword", ["Closes", "fixes", "Resolves"])
def test_the_source_reads_the_comments_of_the_issue_the_pr_names(keyword: str) -> None:
    marker = {"id": 3, "body": _marker("issue", 4), "user": {"login": BOT}, "created_at": ""}
    record = _source(f"{keyword} #5", [marker]).metric_prs()[0]
    assert record.issue_number == 5
    assert [c.body for c in record.issue_comments] == [_marker("issue", 4)]


@pytest.mark.spec039_AC5
def test_a_pr_that_names_no_issue_reads_no_issue_comments() -> None:
    record = _source("No issue here", []).metric_prs()[0]
    assert (record.issue_number, record.issue_comments) == (None, ())


# AC8: the export --------------------------------------------------------------------------------


@pytest.mark.spec039_AC8
def test_the_export_gives_the_counts_per_issue_and_per_step() -> None:
    pr = _pr(_comment(_marker("issue", 4), number=1), _comment(_marker("spec", 1), number=2))
    lines, _ = pr_export(
        pr, project="example", approvers=APPROVERS, trusted=TRUSTED, outcome=Outcome()
    )
    found = {(line["step"], line["count"]) for line in lines if line["kind"] == "questions"}
    assert found == {("issue", 4), ("spec", 1)}
    assert {line["issue"] for line in lines if line["kind"] == "questions"} == {5}


@pytest.mark.spec039_AC8
def test_the_export_gives_no_line_for_a_step_with_no_count() -> None:
    lines, _ = pr_export(
        _pr(), project="example", approvers=APPROVERS, trusted=TRUSTED, outcome=Outcome()
    )
    assert [line for line in lines if line["kind"] == "questions"] == []
