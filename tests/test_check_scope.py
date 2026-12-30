"""What a fix run records about the findings it answers (spec 072)."""

from dataclasses import replace
from pathlib import Path

from tests.test_pipeline_moves import finding
from vidhi.core.check_scope import answered_by, fix_fields
from vidhi.core.ledger import Finding, Ledger
from vidhi.core.markers import read_markers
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
