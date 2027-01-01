"""Blocking findings are counted per review, on the status comment, the weekly file and the export.
No network: GitHub is a stand-in."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from tests.fakes import BOT
from tests.test_metrics_weekly import Source
from tests.test_metrics_weekly import record as pr_record
from tests.totals_fake import APPROVERS, TRUSTED, Hub, context_for, run_record, totals_of
from vidhi.core.github import Comment
from vidhi.core.ledger import Finding, Ledger
from vidhi.core.outcome import Outcome
from vidhi.core.pr_record import PrRecord
from vidhi.core.project import Project, load_project
from vidhi.services.export import run_export
from vidhi.services.metrics import run_metrics
from vidhi.services.ticket_totals import update_totals

BROKEN = "<!-- harness-ledger v1 project=example -->\n```json\n{not json\n```"
LETTERS = {"plan-challenge": "P", "review-tests": "T", "review": "R", "qa": "D"}


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project."""
    return load_project(example_repo)


def _finding(step: str, number: int = 1, **changes: object) -> Finding:
    """One blocking finding of a review."""
    base = Finding(
        f"{LETTERS[step]}{number}",
        step,
        1,
        True,
        "high",
        "AC1" if step == "plan-challenge" else None,
        None,
        None,
        None,
        "Wrong.",
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def _ledger(*findings: Finding) -> str:
    """The findings list comment."""
    return Ledger(findings).to_comment("example")


def _hub(project: Project, ledger: str, *steps: str) -> Hub:
    """Issue 1 with its pull request 2, which holds one run per step and the findings list."""
    hub = Hub(pulls={2: (1,)})
    for step in steps:
        hub.put(2, run_record(project, step=step))
    if ledger:
        hub.put(2, ledger)
    return hub


def _shown(project: Project, hub: Hub) -> str:
    """The totals line of the pull request after it is counted."""
    update_totals(context_for(project, hub), 2, Outcome())
    return totals_of(hub, 2)[0]


@pytest.mark.spec083_AC11
def test_each_review_that_ran_shows_its_blocking_findings(project: Project) -> None:
    ledger = _ledger(
        _finding("plan-challenge", 1),
        _finding("plan-challenge", 2, status="resolved"),
        _finding("review", 1),
        _finding("review", 2, blocking=False),
    )
    hub = _hub(project, ledger, "plan-challenge", "review-tests", "review", "implement")
    assert _shown(project, hub).endswith(
        ". Blocking findings: plan challenge 2, test review 0, code review 1."
    )


@pytest.mark.spec083_AC11
def test_no_review_run_adds_nothing(project: Project) -> None:
    assert "Blocking" not in _shown(project, _hub(project, "", "implement"))


@pytest.mark.spec083_AC12
def test_a_dismissed_finding_is_counted_apart_and_an_accepted_risk_still_counts(
    project: Project,
) -> None:
    ledger = _ledger(
        _finding("review", 1, status="dismissed"),
        _finding("review", 2, status="dismissed", harm="A save is lost."),
    )
    line = _shown(project, _hub(project, ledger, "review"))
    assert line.endswith("Blocking findings: code review 1. Dismissed: 1.")


@pytest.mark.spec083_AC14
def test_a_findings_list_that_cannot_be_read_is_not_known(project: Project) -> None:
    line = _shown(project, _hub(project, BROKEN, "review"))
    assert line.endswith("Blocking findings: not known.")


def _pr(project: Project, number: int, ledger: str, *steps: str, issue: int = 1) -> PrRecord:
    """A merged pull request of an issue with its runs and findings list."""
    bodies = [run_record(project, step=step) for step in steps]
    bodies += [ledger] if ledger else []
    comments = tuple(Comment(number * 100 + i, body, BOT) for i, body in enumerate(bodies))
    return replace(pr_record(number), comments=comments, issue_number=issue)


def _export(project: Project, out: Path, *prs: PrRecord) -> dict[int, dict[str, object]]:
    """The review count lines of the export, by pull request."""
    run_export(Source(*prs), project=project, approvers=APPROVERS, trusted=TRUSTED, out=out)
    lines = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    return {line["pr"]: line for line in lines if line["kind"] == "review_counts"}


def _rows(
    project: Project, out: Path, *prs: PrRecord, partial: bool = False
) -> dict[str, dict[str, str]]:
    """The weekly file's rows, by pull request number."""
    outcome = run_metrics(
        Source(*prs),
        project=project,
        approvers=APPROVERS,
        trusted=TRUSTED,
        out=out,
        partial=partial,
    )
    assert outcome.code == 0, [line.text for line in outcome.lines]
    header, *rows = [line.split(",") for line in out.read_text(encoding="utf-8").splitlines()]
    return {row[0]: dict(zip(header, row, strict=False)) for row in rows}


@pytest.mark.spec083_AC13
def test_the_weekly_file_and_export_give_counts_and_judge_the_whole_ticket(
    project: Project, tmp_path: Path
) -> None:
    prs = (
        _pr(project, 2, _ledger(_finding("review")), "review"),
        _pr(project, 3, "", "review"),
        _pr(project, 4, "", "review-tests", "review", issue=9),
    )
    rows = _rows(project, tmp_path / "prs.csv", *prs)
    assert rows["2"]["blocking_code_review"] == "1"
    assert rows["3"]["blocking_code_review"] == "0"
    assert rows["3"]["blocking_test_review"] == ""
    assert rows["4"]["blocking_test_review"] == "0"
    assert [rows[n]["ticket_clean"] for n in "234"] == ["no", "no", "yes"]
    lines = _export(project, tmp_path / "export.jsonl", *prs)
    assert lines[2]["blocking"] == {"review": 1}
    assert lines[2]["dismissed"] == 0
    assert [lines[n]["clean"] for n in (2, 3, 4)] == ["no", "no", "yes"]


@pytest.mark.spec083_AC13
def test_an_open_pull_request_has_no_counts(project: Project, tmp_path: Path) -> None:
    pr = replace(_pr(project, 2, "", "review"), state="open", merged_at=None)
    row = _rows(project, tmp_path / "prs.csv", pr)["2"]
    assert (row["blocking_code_review"], row["ticket_clean"]) == ("", "")
    assert _export(project, tmp_path / "export.jsonl", pr) == {}


@pytest.mark.spec083_AC14
def test_no_code_review_or_an_unreadable_list_is_unknown(project: Project, tmp_path: Path) -> None:
    prs = (
        _pr(project, 2, "", "review-tests", issue=8),
        _pr(project, 3, BROKEN, "review"),
        _pr(project, 4, "", "review"),
    )
    rows = _rows(project, tmp_path / "prs.csv", *prs)
    assert [rows[n]["ticket_clean"] for n in "234"] == ["unknown"] * 3
    assert rows["3"]["findings_valid"] == ""
    lines = _export(project, tmp_path / "export.jsonl", *prs)
    assert lines[3]["blocking"] is None
    assert lines[4]["clean"] == "unknown"


@pytest.mark.spec083_AC14
def test_a_run_over_part_of_the_history_never_says_clean(project: Project, tmp_path: Path) -> None:
    rows = _rows(project, tmp_path / "prs.csv", _pr(project, 2, "", "review"), partial=True)
    assert rows["2"]["ticket_clean"] == "unknown"


def _clean(project: Project, out: Path, *prs: PrRecord) -> str:
    """The ticket verdict the weekly file gives the last of these pull requests."""
    return _rows(project, out, *prs)[str(prs[-1].number)]["ticket_clean"]


@pytest.mark.spec083_AC14
def test_a_code_review_that_did_not_finish_is_not_a_review(
    project: Project, tmp_path: Path
) -> None:
    stuck = run_record(project, step="review", outcome="stuck")
    ledger = _ledger(_finding("review", blocking=False))
    pr = _pr(project, 2, "")
    pr = replace(pr, comments=(Comment(1, stuck, BOT), Comment(2, ledger, BOT)))
    assert _clean(project, tmp_path / "prs.csv", pr) == "unknown"


@pytest.mark.spec083_AC14
def test_every_merged_code_change_needs_its_own_review(project: Project, tmp_path: Path) -> None:
    reviewed = _pr(project, 2, "", "review")
    unreviewed = _pr(project, 3, "")
    assert _clean(project, tmp_path / "prs.csv", reviewed, unreviewed) == "unknown"
    abandoned = replace(reviewed, state="closed", merged_at=None)
    assert _clean(project, tmp_path / "b.csv", abandoned, unreviewed) == "unknown"


@pytest.mark.spec083_AC14
def test_a_spec_or_plan_change_needs_no_code_review(project: Project, tmp_path: Path) -> None:
    spec = replace(_pr(project, 2, ""), files=("specs/001-a.md", "docs/plans/001-a.md"))
    code = replace(_pr(project, 3, "", "review"), files=("src/a.py",))
    assert _clean(project, tmp_path / "prs.csv", code, spec) == "yes"
    assert _clean(project, tmp_path / "b.csv", spec) == "unknown"
