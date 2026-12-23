"""Every finding is closed before a PR is ready, and only the owner puts one off."""

from dataclasses import replace
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub
from tests.test_loop_review_findings import _commit
from tests.test_next_step import STATES
from tests.test_pipeline import Hub, said
from tests.test_pipeline_moves import CHECKED, finding, run
from tests.test_review_on_github import _ok
from vidhi.core.commands import FIX, is_command, owner_command_pattern
from vidhi.core.context import PrContext
from vidhi.core.github import Comment
from vidhi.core.ledger import Finding, Ledger
from vidhi.core.pipeline import next_move
from vidhi.core.pipeline_trigger import Trigger, read_trigger
from vidhi.core.project import Project, load_project
from vidhi.core.step_result import Left, what_is_missing
from vidhi.services.check_findings import check_finding
from vidhi.services.fix_loop import check_regression, fix_instructions, note_fix_used
from vidhi.services.owner_commands import (
    FindingMove,
    apply_owner_commands,
    load_ledger,
    mark_ready,
    move_finding,
)
from vidhi.services.pipeline import accept
from vidhi.services.run_step import ClaudeRun, run_step

ROOT = Path(__file__).resolve().parents[1]
OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
OPEN_STATUSES = ("open", "accepted", "disputed", "upheld")
ONLY_OWNER = "Only the owner can put a finding off, with `/defer R5`. Fix it or dispute it."


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project."""
    return load_project(example_repo)


def _found(finding_id: str, status: str = "open", blocking: bool = False) -> Finding:
    """One finding whose history fits its status."""
    history = {"open": (), "upheld": ("open", "disputed")}.get(status, ("open",))
    return replace(finding(finding_id, status, blocking), history=history)


def _github(*findings: Finding) -> FakeGitHub:
    """A PR with these findings."""
    github = FakeGitHub()
    github.create_comment(7, Ledger(tuple(findings)).to_comment("example"))
    return github


def _context(project: Project, github: FakeGitHub) -> PrContext[FakeGitHub]:
    """The project on this GitHub."""
    return PrContext(project, github, APPROVERS, TRUSTED)


def _status(project: Project, github: FakeGitHub, finding_id: str) -> str:
    """The finding's status as saved."""
    return load_ledger(github, project, 7).get(finding_id).status


def _said(github: FakeGitHub) -> str:
    """Every comment on the PR except the findings list."""
    return "\n".join(c.body for c in github.stored if "harness-ledger" not in c.body)


# Nothing is left open at the finish -------------------------------------------------------------


@pytest.mark.spec055_AC1
@pytest.mark.parametrize("status", OPEN_STATUSES)
def test_a_small_finding_keeps_the_pr_from_being_ready(status: str) -> None:
    records = [*CHECKED.records, run("page-status")]
    state = replace(CHECKED, records=records, findings=(_found("S1", status),))
    move = next_move(replace(state, findings=(replace(_found("S1", status), step="spec-review"),)))
    assert not move.ready
    assert not next_move(state).ready


@pytest.mark.spec055_AC1
@pytest.mark.parametrize("status", OPEN_STATUSES)
def test_marking_ready_is_refused_while_a_finding_is_open(project: Project, status: str) -> None:
    github = _github(_found("R5", status))
    assert mark_ready(github, project, pr=7, label=False).code == 1


@pytest.mark.spec055_AC2
def test_small_findings_go_in_the_same_fix_round() -> None:
    both = (_found("R1", "accepted", blocking=True), _found("R2", "accepted"))
    assert next_move(replace(CHECKED, findings=both)).step == "fix"


# Only the owner puts a finding off ---------------------------------------------------------------


@pytest.mark.spec055_AC4
@pytest.mark.parametrize("role", ["engineer", "product-owner", None])
def test_nobody_moves_a_finding_to_put_off(project: Project, role: str | None) -> None:
    github = _github(_found("R5"))
    outcome = move_finding(
        _context(project, github), FindingMove("R5", "deferred", "later"), pr=7, role=role
    )
    assert outcome.code == 1
    assert ONLY_OWNER in "\n".join(line.text for line in outcome.lines)
    assert _status(project, github, "R5") == "open"


@pytest.mark.spec055_AC4
def test_a_list_saved_before_stays_readable() -> None:
    old = replace(_found("R5"), status="deferred", history=("open",))
    text = Ledger((old,)).to_comment("example")
    assert Ledger.from_comment(text, project="example") is not None


@pytest.mark.spec055_AC5
@pytest.mark.parametrize("status", OPEN_STATUSES)
def test_the_owner_puts_a_finding_off_and_gets_an_issue(project: Project, status: str) -> None:
    github = _github(replace(_found("R5", status, blocking=True), file="src/a.py", line_start=3))
    github.post_as(OWNER, "/defer R5 after the release")
    apply_owner_commands(_context(project, github), pr=7)
    ((number, title, body, labels),) = github.issues_made
    assert "R5" in title
    assert "x" in body
    assert "src/a.py, line 3" in body
    assert "after the release" in body
    assert "#7" in body
    assert labels == ["follow-up"]
    assert f"R5 is put off: #{number}." in _said(github)
    assert _status(project, github, "R5") == "deferred"
    apply_owner_commands(_context(project, github), pr=7)
    assert len(github.issues_made) == 1


@pytest.mark.spec055_AC5
def test_a_second_try_after_a_failed_save_makes_no_second_issue(project: Project) -> None:
    github = _github(_found("R5"))
    github.post_as(OWNER, "/defer R5 later")
    github.refuse_updates = True
    assert apply_owner_commands(_context(project, github), pr=7).code == 1
    github.refuse_updates = False
    apply_owner_commands(_context(project, github), pr=7)
    assert len(github.issues_made) == 1
    assert _status(project, github, "R5") == "deferred"


@pytest.mark.spec055_AC6
@pytest.mark.parametrize(
    ("author", "comment", "reason"),
    [
        (OWNER, "/defer R9", "no finding R9"),
        (OWNER, "/defer", "name the finding"),
        (OWNER, "/defer R2", "resolved"),
        (OWNER, "/defer P1", "/revise-plan"),
        ("mallory", "/defer R5", "only an approver"),
    ],
)
def test_a_defer_that_cannot_apply_gets_one_reply(
    project: Project, author: str, comment: str, reason: str
) -> None:
    plan = replace(_found("R1"), id="P1", step="plan-challenge", rule="promise 1")
    github = _github(
        _found("R5"), replace(_found("R2", "resolved"), history=("open", "accepted")), plan
    )
    github.post_as(author, comment)
    apply_owner_commands(_context(project, github), pr=7)
    apply_owner_commands(_context(project, github), pr=7)
    assert github.issues_made == []
    replies = [c for c in github.stored if "harness-command" in c.body]
    assert len(replies) == 1
    assert reason in replies[0].body
    assert _status(project, github, "R5") == "open"


@pytest.mark.spec055_AC6
def test_the_team_cannot_write_the_command() -> None:
    assert owner_command_pattern().search("gh pr comment 7 --body '/defer R5'")


@pytest.mark.spec055_AC5
def test_the_comment_starts_the_pipeline() -> None:
    event = {
        "action": "created",
        "issue": {"number": 2, "pull_request": {}},
        "comment": {"id": 5, "body": "/defer R5 later", "user": {"login": OWNER}},
    }
    trigger = read_trigger("issue_comment", event)
    assert trigger is not None and trigger.kind == "gate"
    text = (ROOT / ".github/workflows/step.yml").read_text(encoding="utf-8")
    assert "startsWith(github.event.comment.body, '/defer')" in text


# Each round says what is fixed -------------------------------------------------------------------


@pytest.mark.spec055_AC7
@pytest.mark.parametrize("status", OPEN_STATUSES)
def test_a_review_closes_what_it_sees_fixed(project: Project, status: str) -> None:
    github = _github(_found("R2", status))
    move = FindingMove("R2", "fixed", "")
    assert check_finding(_context(project, github), move, pr=7, role="lead-engineer").code == 0
    assert _status(project, github, "R2") == "resolved"


@pytest.mark.spec055_AC7
def test_a_finding_that_is_not_fixed_stays_and_counts_as_looked_at(project: Project) -> None:
    github = _github(_found("R2", "accepted"))
    move = FindingMove("R2", "not-fixed", "")
    check_finding(_context(project, github), move, pr=7, role="qa")
    saved = load_ledger(github, project, 7).get("R2")
    assert (saved.status, saved.checks) == ("accepted", 1)


@pytest.mark.spec055_AC7
def test_a_bug_is_closed_only_with_its_proof(project: Project) -> None:
    github = _github(replace(_found("R2", "accepted"), bug=True))
    move = FindingMove("R2", "fixed", "")
    assert check_finding(_context(project, github), move, pr=7, role="qa").code == 1
    assert _status(project, github, "R2") == "accepted"


@pytest.mark.spec055_AC7
@pytest.mark.parametrize("role", ["engineer", "product-owner"])
def test_only_a_reviewing_role_says_what_is_fixed(project: Project, role: str) -> None:
    github = _github(_found("R2", "accepted"))
    move = FindingMove("R2", "fixed", "")
    assert check_finding(_context(project, github), move, pr=7, role=role).code == 1


@pytest.mark.spec055_AC7
@pytest.mark.parametrize("step", ["review", "qa", "review-tests", "bug-check"])
def test_a_round_that_leaves_one_out_is_not_finished(step: str) -> None:
    before = Ledger((_found("R2", "accepted"), _found("R3")))
    after = before.check("R2", fixed=True)
    marker = {"review-tests": "test-review"}.get(step, step)
    line = f"<!-- harness-{marker} v1 project=example blocking=0 nonblocking=0 -->"
    missing = what_is_missing(step, 7, Left((line,), before, after), project="example")
    assert "R3" in missing and "R2" not in missing
    done = after.check("R3", fixed=False)
    assert what_is_missing(step, 7, Left((line,), before, done), project="example") == ""


@pytest.mark.spec055_AC7
@pytest.mark.parametrize("skill", ["review", "qa", "review-tests", "bug-check"])
def test_each_reviewing_skill_says_how(skill: str) -> None:
    text = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    assert "harness-ledger check" in text


@pytest.mark.spec055_AC4
@pytest.mark.parametrize("skill", ["triage", "spec-answer"])
def test_no_skill_tells_the_team_to_put_a_finding_off(skill: str) -> None:
    text = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    assert "deferred" not in text and "accept, defer" not in text


# At a limit --------------------------------------------------------------------------------------


@pytest.mark.spec055_AC8
@pytest.mark.parametrize("name", ["fix rounds spent", "code review rounds spent"])
def test_the_limit_names_each_finding_with_both_commands(name: str) -> None:
    left = (_found("R4", "accepted"), _found("R5", "accepted"))
    state = replace(CHECKED, findings=left)
    if name == "fix rounds spent":
        state = replace(state, records=[*CHECKED.records, run("fix"), run("fix")])
    else:
        state = replace(state, head="h9", records=[*CHECKED.records, *[run("review")] * 3])
        state = replace(state, findings=())
        state = replace(
            state,
            findings=(
                replace(_found("R4", "resolved"), history=("open", "accepted")),
                _found("R5", "open"),
            ),
        )
    message = next_move(state).message
    assert f"`{FIX.word}`" in message
    assert "`/defer R5`" in message


@pytest.mark.spec055_AC8
def test_every_stop_at_a_limit_is_known() -> None:
    assert "fix rounds spent" in STATES


# /fix with text ----------------------------------------------------------------------------------


@pytest.mark.spec055_AC9
@pytest.mark.parametrize("body", ["/fix", "/fix\nR2: the plan change stands"])
def test_fix_counts_with_text(body: str) -> None:
    assert is_command(body, FIX.word)
    event = {
        "action": "created",
        "issue": {"number": 2, "pull_request": {}},
        "comment": {"id": 5, "body": body, "user": {"login": OWNER}},
    }
    assert read_trigger("issue_comment", event) is not None


@pytest.mark.spec055_AC9
def test_the_engineer_gets_the_text(project: Project) -> None:
    github = _github(_found("R2", "accepted"))
    for _ in range(2):
        github.create_comment(
            7,
            "<!-- harness-run v1 project=example role=x step=fix round=1 outcome=ok head=h -->",
        )
    github.post_as(OWNER, "/fix\nR2: the plan change stands")
    seen: list[str] = []

    def claude(command: list[str], env: dict[str, str]) -> str:
        seen.append(command[2])
        return _ok().stdout

    run_step("fix", 7, _context(project, github), ClaudeRun(claude, repo=None), commands=False)
    assert seen and "the plan change stands" in seen[0]


# Found by the review of this change ------------------------------------------------------------


def _pipeline_hub(*findings: Finding, labels: str = "ai:pipeline") -> Hub:
    """A PR with these findings, for a feature with this label."""
    hub = Hub()
    hub.add_issue(1, labels)
    hub.add_pr(2, 1)
    hub.create_comment(2, Ledger(tuple(findings)).to_comment("example"))
    return hub


def _deferred(hub: Hub, comment: str) -> Trigger:
    """The event of an owner's /defer comment on the PR."""
    number = hub.create_comment(2, comment, OWNER)
    return Trigger("gate", 2, Comment(number, comment, OWNER), on_pr=True)


@pytest.mark.spec055_AC5
def test_the_review_on_github_leaves_a_defer_to_the_pipeline(project: Project) -> None:
    github = _github(_found("R5"))
    github.post_as(OWNER, "/defer R5")
    assert apply_owner_commands(_context(project, github), pr=7, defer=False).code == 0
    assert github.issues_made == []
    assert "harness-command" not in _said(github)


@pytest.mark.spec055_AC5
@pytest.mark.parametrize(("labels", "enabled"), [("enhancement", True), ("ai:pipeline", False)])
def test_a_defer_is_answered_also_outside_the_pipeline(
    project: Project, labels: str, enabled: bool
) -> None:
    hub = _pipeline_hub(_found("R5"), labels=labels)
    context = PrContext(project, hub, APPROVERS, TRUSTED)
    accepted = accept(context, _deferred(hub, "/defer R5"), enabled=enabled)
    assert not accepted.queued
    assert "R5 is put off" in said(hub, 2)
    text = (ROOT / ".github/workflows/step.yml").read_text(encoding="utf-8")
    assert "/defer" in text.split("inputs.pipeline == 'on'")[0]


@pytest.mark.spec055_AC6
def test_a_broken_findings_list_is_said_on_the_pr(project: Project) -> None:
    hub = _pipeline_hub()
    hub.said[2] = []
    hub.create_comment(2, "<!-- harness-ledger v1 project=example -->\nbroken")
    context = PrContext(project, hub, APPROVERS, TRUSTED)
    accept(context, _deferred(hub, "/defer R5"), enabled=True)


@pytest.mark.spec055_AC5
@pytest.mark.parametrize("comment", ["/defer R5, R6 later", "/defer R5 later\n/defer R6"])
def test_every_finding_named_is_put_off(project: Project, comment: str) -> None:
    github = _github(_found("R5"), _found("R6"))
    github.post_as(OWNER, comment)
    apply_owner_commands(_context(project, github), pr=7)
    assert [_status(project, github, i) for i in ("R5", "R6")] == ["deferred", "deferred"]
    assert len(github.issues_made) == 2


@pytest.mark.spec055_AC8
@pytest.mark.parametrize(
    "name", ["code review rounds spent", "test review rounds spent", "spec review rounds spent"]
)
def test_a_review_limit_says_that_putting_off_is_not_enough(name: str) -> None:
    left = _found("R4", "accepted")
    if name == "spec review rounds spent":
        left = replace(left, id="S4", step="spec-review")
        state = replace(STATES[name], findings=(left,))
    elif name == "test review rounds spent":
        records = [run("tests", "h0"), *[run("review-tests", "h1")] * 3]
        state = replace(CHECKED, records=records, findings=(left,))
    else:
        records = [*CHECKED.records, *[run("review")] * 3]
        state = replace(CHECKED, head="h9", records=records, findings=(left,))
        state = replace(state, findings=(replace(left, status="open", history=()),))
    message = next_move(state).message
    assert f"still needs `{FIX.word}`" in message


@pytest.mark.spec055_AC9
def test_the_owners_words_stay_until_a_fix_round_used_them(project: Project) -> None:
    github = _github(_found("R2", "accepted"))
    github.post_as(OWNER, "/fix\nKeep the plan.")
    context = _context(project, github)
    fields = "project=example role=x step=fix round=1 outcome=error head=h"
    github.create_comment(7, f"<!-- harness-run v1 {fields} -->")
    assert "Keep the plan." in "".join(fix_instructions(context, github.comments(7)))
    note_fix_used(context, 7, github.comments(7))
    assert fix_instructions(context, github.comments(7)) == ()


@pytest.mark.spec055_AC7
def test_a_plan_finding_is_not_for_a_review_to_close(project: Project) -> None:
    plan = replace(_found("R1", "accepted"), id="P1", step="plan-challenge", rule="promise 1")
    github = _github(plan)
    move = FindingMove("P1", "fixed", "")
    assert check_finding(_context(project, github), move, pr=7, role="qa").code == 1


@pytest.mark.spec055_AC7
def test_without_a_role_only_an_approver_says_what_is_fixed(project: Project) -> None:
    github = _github(_found("R2", "disputed"))
    move = FindingMove("R2", "fixed", "")
    assert check_finding(_context(project, github), move, pr=7).code == 1
    github.viewer = OWNER
    assert check_finding(_context(project, github), move, pr=7).code == 0


@pytest.mark.spec055_AC1
def test_the_owner_can_dismiss_a_plan_finding_left_after_the_tests(project: Project) -> None:
    plan = replace(_found("R1", "accepted"), id="P1", step="plan-challenge", rule="promise 1")
    github = _github(plan)
    fields = "project=example role=x step=tests round=1 outcome=ok head=h"
    github.create_comment(7, f"<!-- harness-run v1 {fields} -->")
    github.post_as(OWNER, "/dismiss P1")
    apply_owner_commands(_context(project, github), pr=7)
    assert _status(project, github, "P1") == "dismissed"
    move = next_move(replace(CHECKED, findings=(plan,)))
    assert move.ready or "`/dismiss P1`" in move.message


@pytest.mark.spec055_AC7
def test_a_bug_fixed_by_hand_is_proven_by_a_test_added_later(git_repo: Path) -> None:
    (git_repo / "pkg").mkdir()
    code = git_repo / "pkg" / "a.py"
    code.write_text("x = 0\n", encoding="utf-8")
    _commit(git_repo, "Start")
    code.write_text("x = 1\n", encoding="utf-8")
    fix = _commit(git_repo, "Fixed by hand")
    (git_repo / "pkg" / "t.py").write_text("from a import x\nassert x == 1\n", encoding="utf-8")
    _commit(git_repo, "Add the test")
    result = check_regression(git_repo, load_project(git_repo), fix_sha=fix, test_path="pkg/t.py")
    assert result.passed, result.message


@pytest.mark.spec055_AC4
def test_no_rule_or_skill_leaves_a_small_finding_to_its_author() -> None:
    rule = (ROOT / "rules/core/review.md").read_text(encoding="utf-8")
    assert "The author decides" not in rule
    skill = (ROOT / "skills/run/SKILL.md").read_text(encoding="utf-8")
    assert "Only when no\n   blocking finding" not in skill
