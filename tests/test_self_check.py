"""The engineer checks a change before it is reviewed (spec 048)."""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub
from tests.test_pipeline_moves import APPROVED, BUILT, CHECKED, FROZEN, finding, run
from tests.test_review_on_github import _ok
from vidhi.core.context import PrContext
from vidhi.core.ledger import Finding, Ledger, Status, save_ledger
from vidhi.core.pipeline import next_move
from vidhi.core.project import Project, load_project
from vidhi.core.reviewed import work_began_at
from vidhi.core.run_record import read_run_records
from vidhi.core.self_check import self_check_gaps
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.owner_commands import add_findings, load_ledger
from vidhi.services.run_step import ClaudeRun, run_step

ROOT = Path(__file__).resolve().parent.parent
OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
USES = "## Self-check\n\n### What else uses this\n\nThe two callers of greet. Ran their tests.\n"
R1 = "\n### R1\n\nTried `a | b` and `a && b`: both refused.\n"
R2 = "\n### R2\n\nTried an empty name: refused.\n"
AGAIN = "Run the step again."
NONE = "The step pushed code with no self-check."
NO_USES = "The self-check does not say what else uses the changed code."
NO_R2 = "The self-check does not cover R2."


# What a self-check needs --------------------------------------------------------------------------


@pytest.mark.spec048_AC1
@pytest.mark.spec048_AC2
@pytest.mark.spec048_AC4
@pytest.mark.parametrize(
    ("texts", "message"),
    [
        ([USES + R1 + R2], ""),
        ([USES + R1], f"{NO_R2} {AGAIN}"),
        (["Hello", USES + R1 + R2, USES], ""),
        ([USES + R1 + "\n### R2\n\n<!-- later -->\n"], f"{NO_R2} {AGAIN}"),
        ([R1 + R2], f"{NO_USES} {AGAIN}"),
        ([R1], f"{NO_USES} {NO_R2} {AGAIN}"),
        ([USES], f"The self-check does not cover R1, R2. {AGAIN}"),
        ([], f"{NONE} It has to cover R1, R2. {AGAIN}"),
        (["Fixed."], f"{NONE} It has to cover R1, R2. {AGAIN}"),
    ],
)
def test_everything_missing_is_named_together(texts: list[str], message: str) -> None:
    assert self_check_gaps(texts, ["R1", "R2"]).message == message


@pytest.mark.spec048_AC4
def test_a_build_has_no_finding_to_cover() -> None:
    assert self_check_gaps([USES], []).message == ""
    assert self_check_gaps([], []).message == f"{NONE} {AGAIN}"


# After a build or a fix ---------------------------------------------------------------------------


@pytest.fixture
def repo(git_repo: Path) -> Path:
    """The example project as a git repository with one commit."""
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-qm", "Start")
    return git_repo


@pytest.fixture
def project(repo: Path) -> Project:
    """The example project."""
    return load_project(repo)


def _github(repo: Path, *findings: Finding) -> FakeGitHub:
    """A PR at the repository's commit, with these findings."""
    head = git(repo, "rev-parse", "HEAD")
    github = FakeGitHub(head_sha=head, base_sha=head)
    save_ledger(github, pr=7, ledger=Ledger(findings), project="example")
    return github


def _push(repo: Path, github: FakeGitHub) -> None:
    """Commit a change and make it the PR's current commit."""
    git(repo, "commit", "-q", "--allow-empty", "-m", "Work")
    github.head_sha = git(repo, "rev-parse", "HEAD")


def _set(github: FakeGitHub, project: Project, finding_id: str, status: str) -> None:
    """Give one finding another status, as the engineer or the owner does during a run."""
    ledger = load_ledger(github, project, 7)
    moved = replace(ledger.get(finding_id), status=cast(Status, status))
    items = tuple(moved if f.id == finding_id else f for f in ledger.findings)
    save_ledger(github, pr=7, ledger=Ledger(items), project="example")


def _statuses(github: FakeGitHub, project: Project) -> list[str]:
    """The status of every finding, in order."""
    return [f.status for f in load_ledger(github, project, 7).findings]


def _step(
    step: str,
    project: Project,
    github: FakeGitHub,
    during: Callable[[], object],
    *,
    ok: bool = True,
) -> int:
    """Run one step in which this happens; it finishes or reaches its turn cap."""

    def claude(command: list[str], env: dict[str, str]) -> str:
        during()
        return _ok().stdout if ok else '{"type": "result", "subtype": "error_max_turns"}'

    context = PrContext(project, github, APPROVERS, TRUSTED)
    return run_step(step, 7, context, ClaudeRun(claude, repo=project.root)).code


def _outcomes(github: FakeGitHub) -> list[object]:
    """How each run is recorded."""
    records = read_run_records(github.comments(7), project="example", trusted=TRUSTED)
    return [record.fields["outcome"] for record in records]


def _said(github: FakeGitHub, text: str) -> bool:
    """Whether a comment on the PR is exactly this."""
    return any(
        comment.body in (text, f"The team is working. Do nothing.\n\n{text}")
        for comment in github.comments(7)
    )


@pytest.mark.spec048_AC1
@pytest.mark.spec048_AC4
def test_a_build_with_a_self_check_is_finished_and_one_without_is_not(
    repo: Path, project: Project
) -> None:
    github = _github(repo)
    assert _step("implement", project, github, lambda: _push(repo, github)) == 1
    assert _outcomes(github) == ["error"]
    assert _said(github, f"{NONE} {AGAIN}")

    def build() -> None:
        github.create_comment(7, USES)
        _push(repo, github)

    assert _step("implement", project, github, build) == 0
    assert _outcomes(github) == ["error", "ok"]


@pytest.mark.spec048_AC4
def test_a_second_run_that_pushes_nothing_still_needs_the_self_check(
    repo: Path, project: Project
) -> None:
    github = _github(repo)
    _step("implement", project, github, lambda: _push(repo, github), ok=False)
    assert not _said(github, f"{NONE} {AGAIN}")
    assert _step("implement", project, github, lambda: None) == 1
    assert _step("implement", project, github, lambda: github.create_comment(7, USES)) == 0


@pytest.mark.spec048_AC4
def test_a_step_that_pushed_nothing_needs_no_self_check(repo: Path, project: Project) -> None:
    github = _github(repo)
    assert _step("implement", project, github, lambda: github.create_comment(7, "Dispute")) == 0


@pytest.mark.spec048_AC4
def test_someone_elses_comment_is_no_self_check(repo: Path, project: Project) -> None:
    github = _github(repo)

    def build() -> None:
        github.post_as("someone", USES)
        _push(repo, github)

    assert _step("implement", project, github, build) == 1


@pytest.mark.spec048_AC2
@pytest.mark.spec048_AC4
def test_a_finding_the_self_check_leaves_out_goes_back(repo: Path, project: Project) -> None:
    github = _github(
        repo, finding("R1", "accepted"), finding("R2", "upheld"), finding("R3", "disputed")
    )
    # The gate lets no fix start with a dispute, so the owner's ruling comes with the run.
    _set(github, project, "R3", "open")

    def fix() -> None:
        github.create_comment(7, USES + R1)
        _push(repo, github)
        for finding_id, status in (("R1", "resolved"), ("R2", "resolved"), ("R3", "dismissed")):
            _set(github, project, finding_id, status)

    assert _step("fix", project, github, fix) == 1
    assert _said(github, f"{NO_R2} {AGAIN}")
    assert _statuses(github, project) == ["resolved", "upheld", "dismissed"]
    assert (
        next_move(replace(BUILT, findings=load_ledger(github, project, 7).findings)).step == "fix"
    )

    def cover() -> None:
        github.create_comment(7, USES + R2)
        _set(github, project, "R2", "resolved")

    assert _step("fix", project, github, cover) == 0
    assert _statuses(github, project) == ["resolved", "resolved", "dismissed"]


@pytest.mark.spec048_AC4
@pytest.mark.parametrize("ok", [True, False])
@pytest.mark.parametrize("comment", ["Fixed.", R1])
def test_without_the_general_part_every_fixed_finding_goes_back(
    repo: Path, project: Project, ok: bool, comment: str
) -> None:
    github = _github(repo, finding("R1", "accepted"))

    def fix() -> None:
        github.create_comment(7, comment)
        _push(repo, github)
        _set(github, project, "R1", "resolved")

    assert _step("fix", project, github, fix, ok=ok) == 1
    assert _statuses(github, project) == ["accepted"]


@pytest.mark.spec048_AC4
def test_a_build_finished_by_a_second_run_goes_on_to_the_review() -> None:
    cut_off = [*FROZEN, run("implement", "h1", outcome="error"), run("implement")]
    assert next_move(replace(APPROVED, records=cut_off)).step == "review"
    assert work_began_at(cut_off, "implement") == "h1"
    nothing = [*FROZEN, run("implement", outcome="error"), run("implement")]
    assert "pushed nothing" in next_move(replace(APPROVED, records=nothing)).message
    failed_start = [run("implement", "none", outcome="error"), run("implement", "h1")]
    assert work_began_at(failed_start, "implement") == "h1"
    assert work_began_at([], "implement") is None


# QA waits for a clean review ----------------------------------------------------------------------


@pytest.mark.spec048_AC5
def test_a_small_open_finding_goes_to_triage_before_qa() -> None:
    reviewed = replace(BUILT, records=[*BUILT.records, run("review")])
    small = finding("R1", "open", blocking=False)
    assert next_move(replace(reviewed, findings=(small,))).step == "triage"
    triaged = [*reviewed.records, run("triage")]
    for status, step in (("accepted", "fix"), ("deferred", "qa"), ("resolved", "qa")):
        state = replace(reviewed, records=triaged, findings=(finding("R1", status, False),))
        assert next_move(state).step == step


@pytest.mark.spec048_AC6
def test_a_change_after_qa_is_reviewed_first() -> None:
    fixed = replace(CHECKED, head="h3", records=[*CHECKED.records, run("fix")])
    assert next_move(fixed).step == "review"
    again = replace(fixed, records=[*fixed.records, run("review", "h3")])
    assert next_move(again).step == "qa"


def _qa_refusal(github: FakeGitHub, project: Project) -> str:
    """Why QA may not start by hand, "" when it may."""
    context = PrContext(project, github, APPROVERS, TRUSTED)
    return gate_refusal(GateInput("qa", context, 7, github.comments(7))) or ""


def _record(github: FakeGitHub, step: str, head: str) -> None:
    """Post a finished run record."""
    fields = f"project=example role=x step={step} round=1 outcome=ok head={head}"
    github.create_comment(7, f"<!-- harness-run v1 {fields} -->")


@pytest.mark.spec048_AC5
@pytest.mark.spec048_AC6
def test_by_hand_qa_waits_for_a_clean_review_of_the_current_code(
    repo: Path, project: Project
) -> None:
    github = _github(repo, finding("R1", "open", blocking=False), finding("R2", "deferred", False))
    assert "Run the review step first" in _qa_refusal(github, project)
    _record(github, "review", github.head_sha)
    assert _qa_refusal(github, project) == (
        "Review findings are still open on PR 7: R1. The next step starts once each is closed."
    )
    _set(github, project, "R1", "resolved")
    assert _qa_refusal(github, project) == ""
    reviewed = github.head_sha
    _push(repo, github)
    assert "Run the review step first" in _qa_refusal(github, project)
    _record(github, "page-status", reviewed)
    assert _qa_refusal(github, project) == ""


# The earliest step that could have prevented a finding --------------------------------------------


def _add(github: FakeGitHub, project: Project, **more: object) -> Finding:
    """Hand over one finding as a reviewer does, and read it back."""
    data = {
        "id": "R1", "step": "review", "round": 1, "blocking": True, "confidence": "high",
        "rule": "AC1", "file": "src/app.py", "line_start": 3, "line_end": 3, "evidence": "e",
        **more,
    }  # fmt: skip
    context = PrContext(project, github, APPROVERS, TRUSTED)
    assert add_findings(context, pr=7, findings_json=json.dumps([data]), changed={}).code == 0
    return load_ledger(github, project, 7).get("R1")


@pytest.mark.spec048_AC7
@pytest.mark.parametrize(
    ("step", "line"),
    [("plan", "docs/plans/012-name.md:31"), ("spec", "specs/012-name.md:4-6"), ("code", "")],
)
def test_the_record_keeps_the_step_and_its_line(project: Project, step: str, line: str) -> None:
    found = _add(FakeGitHub(), project, root_step=step, root_line=line)
    assert (found.root_step, found.root_line) == (step, line)


@pytest.mark.spec048_AC7
def test_a_finding_about_the_plan_itself_already_points_to_its_line(project: Project) -> None:
    plan = "docs/plans/012-name.md"
    about = {"file": plan, "line_start": 8, "line_end": 8}
    found = _add(FakeGitHub(), project, root_step="plan", **about)
    assert (found.root_step, found.root_line) == ("plan", f"{plan}:8")
    other = _add(FakeGitHub(), project, root_step="spec", **about)
    assert other.root_step == "unknown"


@pytest.mark.spec048_AC8
@pytest.mark.parametrize("step", ["spec", "plan"])
@pytest.mark.parametrize("line", ["", "src/app.py:3", "docs/plans/012-name.md", "line 4"])
def test_spec_or_plan_with_no_line_is_unknown(project: Project, step: str, line: str) -> None:
    assert _add(FakeGitHub(), project, root_step=step, root_line=line).root_step == "unknown"


@pytest.mark.spec048_AC8
def test_older_records_and_the_owners_command_need_no_line(project: Project) -> None:
    old = replace(finding("R1", "open"), root_step="plan")
    github = FakeGitHub()
    save_ledger(github, pr=7, ledger=Ledger((old,)), project="example")
    body = (
        github.stored[0].body.replace(' "root_line": "",\n', "").replace(',\n  "root_line": ""', "")
    )
    assert "root_line" not in body
    github.update_comment(github.stored[0].id, body)
    assert load_ledger(github, project, 7).get("R1").root_step == "plan"
    changed = Ledger((old,)).set_root("R1", "spec", by="approver")
    assert changed.get("R1").root_step == "spec"


# What the team is told ----------------------------------------------------------------------------


@pytest.mark.spec048_AC1
@pytest.mark.spec048_AC2
@pytest.mark.spec048_AC3
@pytest.mark.parametrize(
    ("skill", "rules"),
    [
        ("implement", ["before you push", "What else uses this", "with a test, before the push"]),
        (
            "fix",
            [
                "before you push",
                "What else uses this",
                "other forms of the reviewer's example",
                "what happened with each",
                "with a test, before the push",
            ],
        ),
    ],
)
def test_the_engineer_is_told_to_check_before_the_push(skill: str, rules: list[str]) -> None:
    text = " ".join((ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8").split())
    assert [rule for rule in rules if rule not in text] == []


@pytest.mark.spec048_AC7
@pytest.mark.parametrize(
    "skill", ["review", "review-tests", "bug-check", "qa", "spec-review", "plan-challenge"]
)
def test_whoever_raises_a_finding_names_the_earliest_step(skill: str) -> None:
    text = " ".join((ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8").split())
    assert "the earliest step that could have prevented it" in text
    assert "root_line" in text
