"""QA reviews each spec before the owner approves it (spec 037).

GitHub is FakeGitHub, Claude is a stand-in runner, and the pipeline's choices are read from plain
data. The skill and rule texts are read as files, since they carry the review's rules to Claude.
"""

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from tests.fakes import FakeGitHub
from tests.test_review_on_github import (
    APPROVERS,
    OWNER,
    TRUSTED,
    Runner,
    _decide,
    _event,
    _ok,
    _review,
)
from vidhi.adapters.claude_cli import ClaudeOutput
from vidhi.core.context import PrContext
from vidhi.core.guard import decide as guard_decide
from vidhi.core.ledger import Finding, Ledger
from vidhi.core.markers import Marker, read_markers
from vidhi.core.pipeline import PrState, next_move
from vidhi.core.project import Project
from vidhi.core.spec_check import find_warnings
from vidhi.core.spec_pr import is_spec_pr, open_blocking_findings
from vidhi.core.steps import STEP_ROLES
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.spec_check import check_spec_file

from .test_review_on_github import project as project

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "spec-review" / "SKILL.md"
ANSWER = ROOT / "skills" / "spec-answer" / "SKILL.md"
SPEC_FILES = ["specs/037-qa-reviews-each-spec.md", "docs/product/spec-writing.md"]
HEAD = "h2"


def _words(path: Path) -> str:
    """A skill's text on one line, so a phrase that wraps in the file is still found."""
    return " ".join(path.read_text(encoding="utf-8").split())


def _finding(
    finding_id: str = "Q1",
    status: str = "open",
    *,
    blocking: bool = True,
    step: str = "spec-review",
) -> Finding:
    """One ledger finding of the spec review (or of another step) with a status."""
    base = Finding.from_dict(
        {
            "id": finding_id,
            "step": step,
            "round": 1,
            "blocking": blocking,
            "confidence": "high",
            "rule": "spec 018",
            "file": None,
            "line_start": None,
            "line_end": None,
            "evidence": "AC3 has two behaviours",
        }
    )
    return replace(base, status=status)  # type: ignore[arg-type]


def _run(step: str, head: str = HEAD) -> Marker:
    """One finished run record."""
    return Marker("run", "ex", {"step": step, "head": head, "outcome": "ok"})


def _state(**changes: Any) -> PrState:
    """A spec PR that is not approved yet."""
    return replace(PrState(spec_approved=False, head=HEAD, spec_pr=True), **changes)


def _context(github: FakeGitHub, project: Project) -> PrContext[FakeGitHub]:
    """The project, the fake GitHub and who counts."""
    return PrContext(project, github, APPROVERS, TRUSTED)


# AC1: it starts on its own, drafts included -------------------------------------------------------


@pytest.mark.spec037_AC1
def test_a_spec_pr_opened_as_a_draft_starts_a_review() -> None:
    github = FakeGitHub(draft=True)
    decision = decide_with_files("pull_request_target", _event("opened"), github, SPEC_FILES)
    assert decision == "review"


@pytest.mark.spec037_AC1
def test_a_draft_that_changes_code_still_starts_nothing() -> None:
    github = FakeGitHub(draft=True)
    files = [*SPEC_FILES, "src/app.py"]
    assert decide_with_files("pull_request_target", _event("opened"), github, files) == "skip"


@pytest.mark.spec037_AC1
def test_the_off_switch_and_the_fork_note_still_apply_to_a_spec_pr() -> None:
    draft = FakeGitHub(draft=True)
    off = decide_with_files("pull_request_target", _event("opened"), draft, SPEC_FILES, "off")
    assert off == "skip"
    fork = FakeGitHub(draft=True, head_repo="someone/fork")
    assert decide_with_files("pull_request_target", _event("opened"), fork, SPEC_FILES) == (
        "fork-note"
    )


def decide_with_files(
    event_name: str,
    event: dict[str, Any],
    github: FakeGitHub,
    files: list[str],
    auto_review: str = "",
) -> str:
    """The action decide() picks for PR 7 that changes these files."""
    github.files = files
    return _decide(event_name, event, github, auto_review, files=files)


@pytest.mark.spec037_AC1
@pytest.mark.parametrize(
    ("files", "expected"),
    [
        (["specs/037-a.md"], True),
        (["specs/037-a.md", "docs/product/page.md"], True),
        (["docs/product/page.md"], False),
        (["specs/037-a.md", "src/app.py"], False),
        (["specs/_template.md"], False),
        ([], False),
    ],
)
def test_a_spec_pr_changes_a_spec_and_nothing_but_specs_and_product_pages(
    files: list[str], expected: bool
) -> None:
    assert is_spec_pr(files) is expected


# AC2: the lead engineer does not review a spec PR -------------------------------------------------


@pytest.mark.spec037_AC2
def test_a_spec_pr_gets_the_spec_review_and_no_lead_engineer_review(project: Project) -> None:
    github = FakeGitHub(files=SPEC_FILES)
    runner = Runner(_ok())
    assert _review(project, github, runner) == 0
    [(command, env, _)] = runner.calls
    assert command[2] == "/vidhi:spec-review 7"
    assert env["HARNESS_ROLE"] == "qa"


@pytest.mark.spec037_AC2
def test_a_code_pr_still_gets_the_lead_engineer_review(project: Project) -> None:
    github = FakeGitHub(files=["src/app.py"])
    runner = Runner(_ok())
    assert _review(project, github, runner) == 0
    assert runner.calls[0][0][2] == "/vidhi:review 7"


@pytest.mark.spec037_AC2
def test_the_review_step_refuses_a_spec_pr_by_hand_too(project: Project) -> None:
    github = FakeGitHub(files=SPEC_FILES)
    refusal = gate_refusal(GateInput("review", _context(github, project), 7, []))
    assert refusal is not None
    assert "spec-review" in refusal


# AC3: in the pipeline, after the spec step and before the approval --------------------------------


@pytest.mark.spec037_AC3
def test_the_pipeline_runs_the_spec_review_before_asking_for_the_approval() -> None:
    assert next_move(_state()).step == "spec-review"


@pytest.mark.spec037_AC3
def test_with_the_review_done_the_pipeline_asks_for_the_approval() -> None:
    move = next_move(_state(records=[_run("spec-review")]))
    assert move.step is None
    assert "/approve-spec" in move.message


@pytest.mark.spec037_AC3
def test_a_bug_or_a_pr_that_is_not_a_spec_pr_has_no_spec_review() -> None:
    assert next_move(_state(spec_pr=False)).step is None


@pytest.mark.spec037_AC3
def test_the_spec_review_has_its_own_step_run_by_qa() -> None:
    assert STEP_ROLES["spec-review"] == "qa"


# AC4, AC5, AC6: what QA checks --------------------------------------------------------------------


@pytest.mark.spec037_AC4
def test_the_skill_redoes_the_cross_spec_check() -> None:
    text = _words(SKILL)
    for word in ("every other spec", "product page", "overlap", "contradiction", "blind spot"):
        assert word in text
    assert "Cross-spec check" in text


@pytest.mark.spec037_AC5
def test_the_skill_applies_the_split_test_unless_the_spec_says_why_it_stays_whole() -> None:
    text = _words(SKILL)
    assert "independent goals" in text
    assert "more than 12 criteria" in text
    assert "more than one capability page" in text
    assert "says why it stays whole" in text


@pytest.mark.spec037_AC6
def test_the_skill_checks_each_criterion_against_the_writing_rules_and_testability() -> None:
    text = _words(SKILL)
    for word in ("one behaviour", "glossary", "failure", "can be tested"):
        assert word in text
    assert "docs/product/README.md" in text


# AC7: findings like any review's, and no file changed ---------------------------------------------


@pytest.mark.spec037_AC7
def test_the_skill_hands_findings_to_the_ledger_with_source_and_confidence() -> None:
    text = _words(SKILL)
    assert "harness-ledger add" in text
    assert "Q1" in text
    assert "confidence" in text
    assert "blocking" in text
    marker = "<!-- harness-spec-review v1 project=ex blocking=1 nonblocking=0 -->"
    assert read_markers(marker, kind="spec-review", project="ex")


@pytest.mark.spec037_AC7
def test_qa_cannot_change_a_spec(project: Project) -> None:
    tool = {"file_path": str(project.root / "specs" / "037-a.md"), "content": "x"}
    assert not guard_decide("qa", "Write", tool, project).allowed


# AC8: the product owner answers each finding ------------------------------------------------------


@pytest.mark.spec037_AC8
def test_the_pipeline_has_the_product_owner_answer_open_findings() -> None:
    state = _state(records=[_run("spec-review")], findings=(_finding("Q1"),))
    assert next_move(state).step == "spec-answer"
    assert STEP_ROLES["spec-answer"] == "product-owner"


@pytest.mark.spec037_AC8
def test_the_skill_changes_the_spec_or_rejects_with_evidence() -> None:
    text = _words(ANSWER)
    assert "change the spec" in text
    assert "reject it with evidence" in text
    assert "harness-ledger move" in text
    assert "disputed" in text


@pytest.mark.spec037_AC8
def test_a_rejected_finding_waits_for_the_owner_to_rule() -> None:
    state = _state(
        records=[_run("spec-review"), _run("spec-answer")], findings=(_finding("Q1", "disputed"),)
    )
    move = next_move(state)
    assert move.step is None
    assert "Q1" in move.message
    assert "/uphold" in move.message


# AC9: no approval counts while a blocking finding is open -----------------------------------------


@pytest.mark.spec037_AC9
def test_an_approval_does_not_count_while_a_blocking_finding_is_open() -> None:
    state = _state(spec_approved=True, spec_pr=False, findings=(_finding("Q1"), _finding("Q2")))
    move = next_move(state)
    assert move.step is None
    assert "Q1" in move.message
    assert "Q2" in move.message
    assert "approval" in move.message


@pytest.mark.spec037_AC9
def test_closed_non_blocking_and_other_steps_findings_do_not_stop_the_approval() -> None:
    findings = (
        _finding("Q1", "resolved"),
        _finding("Q2", "dismissed"),
        _finding("Q3", blocking=False),
        _finding("R1", step="review"),
    )
    assert open_blocking_findings(findings) == []
    state = _state(
        spec_approved=True, spec_pr=False, findings=findings, plan_posted=True, plan_approved=True
    )
    assert next_move(state).step == "tests"


@pytest.mark.spec037_AC9
def test_the_design_and_tests_steps_refuse_naming_the_open_findings(project: Project) -> None:
    github = FakeGitHub()
    github.create_comment(7, Ledger((_finding("Q4"),)).to_comment("example"))
    github.post_as(OWNER, "/approve-spec")
    comments = github.comments(7)
    refusal = gate_refusal(GateInput("tests", _context(github, project), 7, comments))
    assert refusal is not None
    assert "Q4" in refusal


# AC10: the next review looks at what changed ------------------------------------------------------


@pytest.mark.spec037_AC10
def test_a_changed_spec_gets_a_new_spec_review() -> None:
    state = _state(records=[_run("spec-review", "h1")])
    assert next_move(state).step == "spec-review"


@pytest.mark.spec037_AC10
def test_the_skill_looks_only_at_the_changes_and_the_open_findings() -> None:
    text = _words(SKILL)
    assert "since the previous spec review" in text
    assert "still open" in text


# AC11: a review that does not finish --------------------------------------------------------------


@pytest.mark.spec037_AC11
def test_a_spec_review_past_its_time_limit_says_so_and_records_no_findings(
    project: Project,
) -> None:
    github = FakeGitHub(files=SPEC_FILES)
    ledger = Ledger((_finding("Q1"),)).to_comment("example")
    github.create_comment(7, ledger)

    def adds_a_finding() -> None:
        github.update_comment(1, Ledger((_finding("Q1"), _finding("Q2"))).to_comment("example"))

    runner = Runner(ClaudeOutput(stdout="", timed_out=True), during=adds_a_finding)
    assert _review(project, github, runner, timeout_s=60) == 1
    assert github.stored[0].body == ledger
    assert any("did not finish" in c.body for c in github.stored)


# AC12: the spec check warns, and does not fail ----------------------------------------------------

SPEC = """# 900: Example

- **Status:** draft
- **Plan review:** not needed (text only)

## Goal

Something.

## Out of scope

Nothing.

## Journeys

1. A step.

## Assumptions

None.

## Acceptance criteria

{criteria}

## Decisions

None.
"""


def _spec(criteria: list[str]) -> str:
    """A spec with these criteria, each already in the standard form."""
    lines = [f"- **AC{n}** {text} (issue #1)" for n, text in enumerate(criteria, start=1)]
    return SPEC.format(criteria="\n".join(lines))


@pytest.mark.spec037_AC12
def test_more_than_twelve_criteria_is_a_warning() -> None:
    warnings = find_warnings(_spec([f"The owner sees item {n}." for n in range(13)]))
    assert [w.kind for w in warnings] == ["size"]
    assert find_warnings(_spec([f"The owner sees item {n}." for n in range(12)])) == []


@pytest.mark.spec037_AC12
@pytest.mark.parametrize("word", ["fast", "clear", "easy", "properly"])
def test_a_vague_word_with_no_number_is_a_warning(word: str) -> None:
    [warning] = find_warnings(_spec([f"The page loads {word}."]))
    assert warning.kind == "vague"
    assert word in warning.what


@pytest.mark.spec037_AC12
def test_a_vague_word_next_to_a_number_is_not_a_warning() -> None:
    assert find_warnings(_spec(["The page loads fast: in under 2 seconds."])) == []


@pytest.mark.spec037_AC12
def test_the_check_still_passes_and_prints_the_warnings(tmp_path: Path) -> None:
    (tmp_path / "specs").mkdir()
    text = _spec(["It is easy."]) + "\n## Proof\n\n| AC1 | Open the page | One button |\n"
    (tmp_path / "specs" / "900-example.md").write_text(text, encoding="utf-8")
    result = check_spec_file(tmp_path, "specs/900-example.md")
    assert result.passed
    assert "Warning" in result.message
    assert "easy" in result.message
