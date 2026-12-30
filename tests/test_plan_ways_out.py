"""Every plan stop has a way out, and /fix does what it says (spec 068)."""

from dataclasses import replace
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub, with_result
from tests.plan_fakes import (
    APPROVE,
    CHALLENGED,
    OWNER,
    PLANNED,
    bodies,
    claude,
    context,
    plan_pr,
    record,
    refusal,
    step,
)
from tests.test_pipeline import Hub
from tests.test_plan_standing import plan_finding
from vidhi.core.context import PrContext
from vidhi.core.ledger import Ledger, save_ledger
from vidhi.core.markers import Marker
from vidhi.core.pipeline import PrState, Trigger, next_move
from vidhi.core.project import Project, load_project
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.owner_commands import apply_owner_commands, load_ledger
from vidhi.services.pipeline import accept
from vidhi.services.run_step import ClaudeRun, run_step

ROOT = Path(__file__).resolve().parent.parent
DISMISS_P1 = "Comment `/dismiss P1` to close it."
STOP_DISMISS_P1 = "Comment `/dismiss P1` and the plan goes on without it."


@pytest.fixture
def project(example_repo: Path) -> Project:
    """The example project from conftest."""
    return load_project(example_repo)


def _status(github: FakeGitHub, project: Project) -> list[str]:
    """The status of each finding."""
    return [f.status for f in load_ledger(github, project, 7).findings]


@pytest.mark.spec068_AC4
@pytest.mark.parametrize("status", ["open", "accepted"])
def test_an_approver_dismisses_any_unclosed_plan_finding(project: Project, status: str) -> None:
    github = plan_pr(PLANNED, findings=(plan_finding(status=status),))
    github.post_as(OWNER, "/dismiss P1")
    apply_owner_commands(context(project, github), pr=7)
    assert _status(github, project) == ["dismissed"]
    assert f"P1: {status}, now dismissed." in bodies(github)


@pytest.mark.spec068_AC4
def test_a_dismissal_outlives_a_challenge_that_fails(project: Project) -> None:
    kept = (plan_finding("P1"), plan_finding("P2", "accepted"))
    github = plan_pr(PLANNED, findings=kept)

    def meanwhile() -> None:
        github.post_as(OWNER, "/dismiss P1")
        apply_owner_commands(context(project, github), pr=7)
        ledger = load_ledger(github, project, 7)
        save_ledger(
            github,
            pr=7,
            ledger=ledger.move("P2", "resolved", reply="closed", regression_checked=True),
            project="example",
        )

    step("plan-challenge", project, github, ok=False, during=meanwhile)
    assert _status(github, project) == ["dismissed", "accepted"]


@pytest.mark.spec068_AC5
def test_the_round_limit_stop_names_every_way_out() -> None:
    runs = [Marker("run", "example", {"step": "plan-challenge", "outcome": "ok"})] * 3
    state = PrState(
        spec_approved=True,
        head="c1",
        plan_posted=True,
        plan_to_answer=("P1",),
        records=runs,
        findings=(plan_finding(),),
    )
    message = next_move(state).message
    for command in ("`/fix`", "`/revise-plan`", STOP_DISMISS_P1):
        assert command in message


@pytest.mark.spec068_AC5
def test_the_open_findings_stop_names_every_way_out() -> None:
    state = PrState(
        spec_approved=True,
        head="c1",
        plan_posted=True,
        plan_challenged=True,
        plan_unclosed=("P1",),
        findings=(plan_finding(),),
    )
    message = next_move(state).message
    assert "`/revise-plan`" in message
    assert STOP_DISMISS_P1 in message


@pytest.mark.spec068_AC5
def test_refusals_name_every_way_out(project: Project) -> None:
    disputed = (plan_finding(status="disputed"),)
    github = plan_pr(PLANNED, CHALLENGED, (OWNER, APPROVE), findings=disputed)
    assert DISMISS_P1 in refusal("tests", github, project)
    step("tests", project, github, ok=False)
    assert DISMISS_P1 in bodies(github).split("This approval does not count")[1]
    github.post_as(OWNER, "/defer P1")
    apply_owner_commands(context(project, github), pr=7)
    assert "/dismiss P1" in github.comments(7)[-1].body


def _fix_pr(*records: str) -> FakeGitHub:
    """A PR with these run records and /fix comments, in order."""
    github = plan_pr()
    for body in records:
        github.post_as(OWNER if body.startswith("/") else BOT, body)
    return github


def _fix_refusal(project: Project, github: FakeGitHub, number: int) -> str:
    """Why the fix round with this number may not start, or ""."""
    gate = GateInput("fix", context(project, github), 7, github.comments(7), number)
    return gate_refusal(gate) or ""


FIXED = record("fix", fix=0)


@pytest.mark.spec068_AC7
def test_a_fix_comment_allows_one_more_round_that_starts_after_it(project: Project) -> None:
    github = _fix_pr(FIXED, FIXED)
    assert "cap" in _fix_refusal(project, github, 3)
    github.post_as(OWNER, "/fix")
    assert _fix_refusal(project, github, 3) == ""
    asked = str(github.comments(7)[-1].id)
    github.post_as(BOT, record("fix", fix=asked))
    assert "cap" in _fix_refusal(project, github, 4)


@pytest.mark.spec068_AC7
def test_a_fix_posted_while_a_round_runs_counts_for_the_next(project: Project) -> None:
    github = _fix_pr(FIXED, FIXED, "/fix")
    github.post_as(BOT, record("fix", fix=0))
    assert _fix_refusal(project, github, 4) == ""


@pytest.mark.spec068_AC7
def test_old_records_do_not_earn_a_new_round(project: Project) -> None:
    github = _fix_pr("/fix", record("fix"), record("fix"), record("fix"))
    assert "cap" in _fix_refusal(project, github, 4)


@pytest.mark.spec068_AC7
def test_the_run_record_names_the_latest_fix(project: Project) -> None:
    github = plan_pr(PLANNED, (OWNER, "/fix"))
    asked = github.comments(7)[-1].id
    step("plan", project, github, ok=False)
    assert f" fix={asked}" in bodies(github)


@pytest.mark.spec068_AC8
def test_fix_lines_reach_each_step_until_one_that_changes_the_work(project: Project) -> None:
    github = plan_pr(PLANNED, (OWNER, "/fix\nkeep the old name"))
    prompts: list[str] = []

    def heard(name: str, *, done: bool = False) -> str:
        def run(command: list[str], env: dict[str, str]) -> str:
            prompts.append(" ".join(command))
            return claude()(command, env)

        act = with_result(github, name, run) if done else run
        run_step(name, 7, context(project, github), ClaudeRun(act))
        return prompts[-1]

    assert "keep the old name" in heard("plan-challenge")
    assert "keep the old name" in heard("plan", done=True)
    assert "keep the old name" not in heard("plan-challenge")


@pytest.mark.spec068_AC8
def test_the_walkthrough_never_gets_the_fix_lines(project: Project) -> None:
    github = plan_pr(PLANNED, (OWNER, "/fix\nkeep the old name"))
    prompts: list[str] = []

    def run(command: list[str], env: dict[str, str]) -> str:
        prompts.append(" ".join(command))
        return claude()(command, env)

    run_step("walkthrough", 7, context(project, github), ClaudeRun(run))
    assert prompts
    assert "keep the old name" not in prompts[0]


def _pipeline(project: Project, *labels: str) -> tuple[Hub, PrContext[Hub]]:
    """A pipeline PR 2 for issue 1 with a disputed code finding."""
    hub = Hub()
    hub.add_issue(1, "ai:pipeline", *labels)
    hub.add_pr(2, 1)
    finding = replace(plan_finding("P3", "disputed"), id="R3", step="review")
    ledger = Ledger((finding,)).to_comment("example")
    hub.create_comment(2, ledger)
    hub.create_comment(2, "/approve-spec", "owner")
    return hub, PrContext(project, hub, frozenset({"owner"}), frozenset({BOT}))


def _fix(context_: PrContext[Hub], hub: Hub, author: str = "owner", *, enabled: bool = True):
    """Post /fix on PR 2 and accept it."""
    hub.create_comment(2, "/fix", author)
    trigger = Trigger("gate", 2, hub.comments(2)[-1], on_pr=True)
    accepted = accept(context_, trigger, enabled=enabled)
    return accepted, hub.comments(2)[-1].body


@pytest.mark.spec068_AC9
@pytest.mark.parametrize(
    ("labels", "author", "enabled", "why"),
    [
        ((), "owner", True, "Comment `/uphold R3` and the team fixes it."),
        (("ai:running",), "owner", True, "is already running"),
        ((), "mallory", True, "ignored"),
        ((), "owner", False, "The pipeline is off"),
    ],
)
def test_a_fix_that_starts_nothing_says_why(
    project: Project, labels: tuple[str, ...], author: str, enabled: bool, why: str
) -> None:
    hub, context_ = _pipeline(project, *labels)
    accepted, reply = _fix(context_, hub, author, enabled=enabled)
    assert not accepted.queued
    assert "`/fix`" in reply
    assert why in reply


@pytest.mark.spec068_AC9
def test_the_workflow_reads_fix_with_the_pipeline_off() -> None:
    text = (ROOT / ".github" / "workflows" / "step.yml").read_text(encoding="utf-8")
    always = text.split("  accept:", 1)[1].split("inputs.pipeline == 'on'", 1)[0]
    assert "startsWith(github.event.comment.body, '/fix')" in always
