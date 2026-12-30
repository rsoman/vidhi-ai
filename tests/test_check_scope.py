"""What a fix run records about the findings it answers (spec 072)."""

from dataclasses import replace
from pathlib import Path

from tests.test_pipeline_moves import finding
from vidhi.core.check_scope import (
    NEVER_CHECKED,
    NO_FINDING,
    UNCHANGED,
    answered_by,
    fix_fields,
    scope_of,
)
from vidhi.core.ledger import Finding, Ledger
from vidhi.core.markers import Marker, read_markers
from vidhi.core.project import load_project
from vidhi.core.run_record import Usage, format_record


def _plan_finding() -> Finding:
    """A finding about the plan, waiting for the engineer."""
    data = {**finding("R9", "accepted").as_data(), "id": "P1", "step": "plan-challenge"}
    return replace(Finding.from_dict(data), status="accepted")


def _ledger() -> Ledger:
    """Waiting findings of the code, one of the plan, one still open and one resolved."""
    return Ledger(
        (
            finding("R2", "accepted", blocking=False),
            replace(finding("D1", "upheld", blocking=False), id="D1", step="qa"),
            finding("R3", "open"),
            finding("R1", "resolved"),
            _plan_finding(),
        )
    )


def test_a_fix_answers_the_accepted_and_upheld_findings_of_the_code() -> None:
    """The same set the pipeline sends to the fix step; plan findings are left out."""
    assert answered_by(_ledger()) == ("R2", "D1")


def test_the_fix_record_holds_the_answered_ids_only_for_the_fix_step() -> None:
    """Other steps write nothing, and a fix with nothing waiting writes nothing."""
    assert fix_fields("fix", _ledger()) == ("answered=R2,D1",)
    assert fix_fields("implement", _ledger()) == ()
    assert fix_fields("fix", Ledger()) == ()


def test_the_record_writes_the_extra_fields_and_they_are_read_back(example_repo: Path) -> None:
    """The field survives the comment, as a marker value."""
    project = load_project(example_repo)
    record = format_record(
        project,
        role="engineer",
        step="fix",
        round_number=1,
        harness="h",
        head="c1",
        usage=Usage(1, 1, 1, 1, 1, 1, 0.1),
        outcome="ok",
        extra=fix_fields("fix", _ledger()),
    )
    marker = read_markers(record, kind="run", project=project.id)[0]
    assert marker.fields["answered"] == "R2,D1"


def _run(step: str, head: str, outcome: str = "ok", **more: str) -> Marker:
    """One run record."""
    return Marker("run", "ex", {"step": step, "head": head, "outcome": outcome, **more})


def _line(step: str, records: list[Marker], head: str) -> str:
    """What the report of the next check starts with."""
    return scope_of(step, records, Ledger(), head).line


def test_a_rebuild_after_a_check_is_a_full_check() -> None:
    """A build between the last check and the fix is more than a fix to read."""
    records = [_run("implement", "c1"), _run("review", "c1")]
    records += [_run("implement", "c2"), _run("fix", "c3", answered="R2")]
    assert _line("review", records, "c4") == ""


def test_a_fix_that_moved_nothing_is_a_full_check() -> None:
    """The PR is where the last check left it."""
    records = [_run("implement", "c1"), _run("review", "c1"), _run("fix", "c1", answered="R2")]
    assert _line("review", records, "c1") == UNCHANGED


def test_a_check_with_no_known_commit_is_a_full_check() -> None:
    """A record with no commit, or the word none, gives nothing to read from."""
    for start in ("none", ""):
        records = [_run("implement", "c1"), _run("review", start), _run("fix", "c1", answered="R2")]
        assert _line("review", records, "c2") == NEVER_CHECKED["review"]


def test_an_answered_id_the_findings_list_does_not_have_is_not_used() -> None:
    """Only findings the harness knows reach the prompt."""
    records = [_run("implement", "c1"), _run("review", "c1"), _run("fix", "c1", answered="R99")]
    assert _line("review", records, "c2") == NO_FINDING
