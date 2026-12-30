"""A spec approval stands until the text of a criterion changes (spec 056)."""

from dataclasses import replace
from pathlib import Path

import pytest

from tests.conftest import write_settings
from tests.fakes import BOT
from tests.test_next_step import spec_finding
from tests.test_pipeline import OWNER, Claude, Hub, said
from tests.test_pipeline_moves import finding, run
from vidhi.core.context import PrContext
from vidhi.core.github import Comment
from vidhi.core.ledger import Finding, Ledger, save_ledger
from vidhi.core.markers import Marker
from vidhi.core.pipeline import Move, PrState, Trigger, next_move
from vidhi.core.project import load_project
from vidhi.services.around_step import pass_gates
from vidhi.services.early_spec_approval import answer_early_approvals
from vidhi.services.gates import GateInput
from vidhi.services.pipeline import accept
from vidhi.services.pipeline_plan import plan_feature
from vidhi.services.run_step import ClaudeRun, run_step

ISSUE, PR = 1, 2
SPEC = "specs/001-greeting.md"
APPROVE = "/approve-spec"
FIRST = {1: "The owner sees a greeting.", 3: "The greeting has the owner's name."}
NOTED = f"Noted: `{APPROVE}` from {OWNER} approves the criteria as they are at commit"
AGAIN = f"Comment `{APPROVE}` to approve the criteria as they are now."
LATER = (
    "plan-challenge",
    "review-tests",
    "triage",
    "implement",
    "review",
    "fix",
    "qa",
    "page-status",
    "walkthrough",
)


def spec_text(criteria: dict[int, str], goal: str = "Greet the owner.") -> str:
    """A spec with these criteria."""
    rows = "\n".join(f"- **AC{number}** {text}" for number, text in criteria.items())
    return f"# Spec 001\n\n## Goal\n\n{goal}\n\n## Acceptance criteria\n\n{rows}\n\n## Proof\n"


@pytest.fixture
def hub() -> Hub:
    """A spec PR of the pipeline whose first commit QA has reviewed."""
    hub = Hub(files=[SPEC])
    hub.add_issue(ISSUE, "ai:pipeline")
    hub.add_pr(PR, ISSUE)
    hub.contents[f"h1:{SPEC}"] = spec_text(FIRST)
    reviewed(hub, 1)
    return hub


@pytest.fixture
def context(tmp_path: Path, hub: Hub) -> PrContext[Hub]:
    """The example project on that GitHub."""
    write_settings(tmp_path)
    return PrContext(load_project(tmp_path), hub, frozenset({OWNER}), frozenset({OWNER, BOT}))


def reviewed(hub: Hub, round_number: int) -> None:
    """QA finished a review of the PR's latest commit."""
    record(hub, "spec-review", "qa", round_number)


def record(hub: Hub, step: str, role: str = "engineer", round_number: int = 1) -> None:
    """A step finished on the PR's latest commit."""
    head = hub.prs[PR].head_sha
    fields = f"project=example role={role} step={step} round={round_number} outcome=ok head={head}"
    hub.create_comment(PR, f"<!-- harness-run v1 {fields} -->")


def approve(context: PrContext[Hub], author: str = OWNER) -> None:
    """The approval arrives on the PR and the pipeline reads it."""
    number = context.github.create_comment(PR, APPROVE, author)
    accept(context, Trigger("gate", PR, Comment(number, APPROVE, author), on_pr=True))


def push(hub: Hub, head: str, criteria: dict[int, str], goal: str = "Greet the owner.") -> None:
    """The product owner pushes a new version of the spec."""
    hub.prs[PR] = replace(hub.prs[PR], head_sha=head)
    hub.contents[f"{head}:{SPEC}"] = spec_text(criteria, goal)


def found(hub: Hub, *findings: Finding) -> None:
    """The findings list on the PR."""
    save_ledger(hub, pr=PR, ledger=Ledger(findings), project="example")


def closed(finding_id: str, status: str = "resolved", *, blocking: bool = False) -> Finding:
    """A finding of the spec review that is no longer open."""
    base = spec_finding(finding_id, status, blocking)
    return replace(base, history=("open", "accepted"))


def move(context: PrContext[Hub]) -> Move:
    """What the pipeline does next."""
    return plan_feature(context, context.github.issue(ISSUE), fresh=False).move


def refusal(context: PrContext[Hub], step: str) -> str:
    """Why the step may not start on the owner's computer, "" when it may."""
    comments = context.github.comments(PR)
    return pass_gates(GateInput(step, context, PR, comments)) or ""


# The approval stands -----------------------------------------------------------------------------


@pytest.mark.spec056_AC1
def test_an_approval_stands_while_a_small_finding_is_answered(
    hub: Hub, context: PrContext[Hub]
) -> None:
    """The proof case: only the goal changes, so no second approval is needed."""
    found(hub, spec_finding("S5", "open", blocking=False))
    approve(context)
    assert move(context).step == "spec-answer"
    record(hub, "spec-answer", "product-owner")
    push(hub, "h2", FIRST, goal="Greet each owner.")
    found(hub, closed("S5"))
    assert move(context).step == "spec-review"
    # The second review finds something small too, after the approval was posted.
    reviewed(hub, 2)
    later = replace(spec_finding("S6", "open", blocking=False), round=2)
    found(hub, closed("S5"), later)
    answer_early_approvals(context, pr=PR)
    record(hub, "spec-answer", "product-owner", 2)
    found(hub, replace(later, status="resolved", history=("open", "accepted")))
    assert move(context).step == "plan"
    assert "Your approval came before" not in said(hub, PR)
    assert refusal(context, "plan") == ""


@pytest.mark.spec056_AC1
def test_an_approval_before_the_first_review_ended_is_still_answered(
    hub: Hub, context: PrContext[Hub]
) -> None:
    """Nobody had reviewed the spec yet, so the older rule holds."""
    hub.said[PR] = []
    approve(context)
    reviewed(hub, 1)
    found(hub, spec_finding("S1", "open", blocking=False))
    answer_early_approvals(context, pr=PR)
    assert "Your approval came before QA's review finished, and S1 is open." in said(hub, PR)
    assert NOTED not in said(hub, PR)
    found(hub, closed("S1"))
    assert move(context).step is None


@pytest.mark.spec056_AC1
def test_an_approval_during_a_blocking_finding_counts_once_it_is_closed(
    hub: Hub, context: PrContext[Hub]
) -> None:
    """The finding stops the work, and the approval needs no repeat when no criterion changed."""
    found(hub, spec_finding("S1", "accepted"))
    approve(context)
    record(hub, "spec-answer", "product-owner")
    assert move(context).step is None
    found(hub, closed("S1", "dismissed", blocking=True))
    assert move(context).step == "plan"


@pytest.mark.spec056_AC1
def test_line_breaks_and_spaces_do_not_count_as_a_change(hub: Hub, context: PrContext[Hub]) -> None:
    """The same words, wrapped in another way."""
    approve(context)
    push(hub, "h2", {**FIRST, 3: "The  greeting has\n  the owner's name."})
    reviewed(hub, 2)
    assert move(context).step == "plan"
    assert refusal(context, "plan") == ""


# What the approval was given for -----------------------------------------------------------------


@pytest.mark.spec056_AC1
def test_the_approval_is_noted_once_with_its_commit(hub: Hub, context: PrContext[Hub]) -> None:
    """The commit is the one at the moment the approval arrived."""
    approve(context)
    push(hub, "h2", FIRST)
    reviewed(hub, 2)
    move(context)
    refusal(context, "plan")
    assert said(hub, PR).count(NOTED) == 1
    assert f"{NOTED} h1." in said(hub, PR)


@pytest.mark.spec056_AC1
def test_someone_elses_approval_is_not_noted(hub: Hub, context: PrContext[Hub]) -> None:
    """Only an approver approves."""
    approve(context, "someone")
    assert "Noted" not in said(hub, PR)
    assert move(context).step is None


@pytest.mark.spec056_AC2
def test_an_approval_from_before_this_version_is_noted_at_the_next_step(
    hub: Hub, context: PrContext[Hub]
) -> None:
    """An open PR may hold an approval without a note. It counts for the spec as it is now."""
    hub.create_comment(PR, APPROVE, OWNER)
    assert refusal(context, "plan") == ""
    assert f"{NOTED} h1." in said(hub, PR)
    push(hub, "h2", {**FIRST, 3: "Changed."})
    reviewed(hub, 2)
    assert move(context).step is None


@pytest.mark.spec056_AC2
def test_a_note_by_someone_else_does_not_count(hub: Hub, context: PrContext[Hub]) -> None:
    """Nobody but the harness says what was approved."""
    approve(context)
    push(hub, "h2", {**FIRST, 3: "Changed."})
    reviewed(hub, 2)
    approval = next(c.id for c in hub.comments(PR) if c.body == APPROVE)
    fields = f"project=example approval={approval} head=h2"
    hub.create_comment(PR, f"<!-- harness-spec-pin v1 {fields} -->", "someone")
    assert move(context).step is None


# A criterion changed -----------------------------------------------------------------------------


@pytest.mark.spec056_AC2
def test_a_changed_word_stops_with_the_old_and_the_new_text(
    hub: Hub, context: PrContext[Hub]
) -> None:
    """The proof case."""
    approve(context)
    push(hub, "h2", {**FIRST, 3: "The greeting has the owner's login."})
    reviewed(hub, 2)
    assert move(context).message == (
        "Your turn.\n\nWhat you do now\n\n"
        f"{AGAIN}\n\n"
        "Why: AC3 changed after your approval.\n"
        "- Before: The greeting has the owner's name.\n"
        "- Now: The greeting has the owner's login."
    )


@pytest.mark.spec056_AC2
def test_each_changed_added_and_removed_criterion_is_shown(
    hub: Hub, context: PrContext[Hub]
) -> None:
    """All of them in one message."""
    approve(context)
    push(hub, "h2", {3: "Changed.", 4: "New."})
    reviewed(hub, 2)
    message = move(context).message
    assert "AC1 was removed after your approval.\n- Before: The owner sees a greeting." in message
    assert "AC3 changed after your approval.\n- Before: The greeting has" in message
    assert "AC4 was added after your approval.\n- Now: New." in message


@pytest.mark.spec056_AC2
def test_approving_again_carries_on(hub: Hub, context: PrContext[Hub]) -> None:
    """The latest approval is the one that counts."""
    approve(context)
    push(hub, "h2", {**FIRST, 3: "Changed."})
    reviewed(hub, 2)
    approve(context)
    assert move(context).step == "plan"
    assert refusal(context, "plan") == ""


@pytest.mark.spec056_AC2
@pytest.mark.parametrize("step", ["plan", "tests", *(s for s in LATER if s != "walkthrough")])
def test_a_later_change_stops_every_step(hub: Hub, context: PrContext[Hub], step: str) -> None:
    """Also when the spec changes during the build, on GitHub and on the computer."""
    approve(context)
    hub.files = [SPEC, "src/app.py"]
    push(hub, "h2", {**FIRST, 3: "Changed."})
    why = move(context).message
    assert "AC3 changed after your approval." in why
    refused = refusal(context, step)
    assert "AC3 changed after your approval." in refused
    assert AGAIN in refused


@pytest.mark.spec056_AC2
@pytest.mark.parametrize("step", ["triage", "fix", "review"])
def test_a_pr_without_a_spec_approval_is_not_held_back(
    hub: Hub, context: PrContext[Hub], step: str
) -> None:
    """A bug fix has no spec to approve."""
    hub.files = ["src/app.py"]
    assert "after your approval" not in refusal(context, step)


# Rounds that only check small answers ------------------------------------------------------------


def review(round_number: int) -> Marker:
    """QA's finished review with this number, of an older commit."""
    base = run("spec-review", f"old{round_number}")
    return replace(base, fields={**base.fields, "round": round_number})


def raised(round_number: int, *, blocking: bool) -> Finding:
    """A closed finding that QA raised in this round."""
    base = finding(f"S{round_number}", "resolved", blocking)
    return replace(base, step="spec-review", round=round_number, history=("open", "accepted"))


def after_rounds(*blocking: bool) -> Move:
    """The next move once these QA rounds are over, each of which found one problem."""
    rounds = list(enumerate(blocking, 1))
    state = PrState(
        spec_approved=False,
        head="new",
        spec_pr=True,
        records=[review(number) for number, _ in rounds],
        findings=tuple(raised(number, blocking=stops) for number, stops in rounds),
    )
    return next_move(state)


@pytest.mark.spec056_AC3
@pytest.mark.parametrize(
    ("rounds", "runs"),
    [
        # The proof case: round 3 only checked a small answer, and found something that blocks.
        ((True, False, True), True),
        ((True, True, True), False),
        ((True, True, False), False),
        ((True, True, False, False), False),
        # Rounds 2, 3 and 4 are free; the fifth counts again.
        ((False, False, False, False), True),
        ((False, False, False, False, False), True),
        ((False, False, False, False, False, True, True), False),
    ],
)
def test_a_round_that_checks_small_answers_is_free(rounds: tuple[bool, ...], runs: bool) -> None:
    """Three rounds count, plus at most three free ones in a row."""
    assert (after_rounds(*rounds).step == "spec-review") is runs


@pytest.mark.spec056_AC2
def test_a_spec_change_taken_out_of_the_pr_is_seen(hub: Hub, context: PrContext[Hub]) -> None:
    """Restoring the old file takes it out of the PR's changes, but not out of the approval."""
    approve(context)
    hub.files = ["src/app.py"]
    push(hub, "h2", {1: FIRST[1]})
    assert "AC3 was removed after your approval." in move(context).message


@pytest.mark.spec056_AC2
def test_a_spec_deleted_from_the_pr_is_seen(hub: Hub, context: PrContext[Hub]) -> None:
    """A new spec that is gone again."""
    approve(context)
    hub.files = []
    hub.prs[PR] = replace(hub.prs[PR], head_sha="h2")
    hub.contents = {f"h1:{SPEC}": spec_text(FIRST)}
    assert "AC1 was removed after your approval." in move(context).message


@pytest.mark.spec056_AC2
@pytest.mark.parametrize("more", ["\nnever by login.", "\n\nNever by login.", "\n- by login"])
def test_text_below_a_criterion_counts(hub: Hub, context: PrContext[Hub], more: str) -> None:
    """A wrapped line or a list belongs to the criterion above it."""
    approve(context)
    push(hub, "h2", {**FIRST, 3: FIRST[3] + more})
    reviewed(hub, 2)
    assert "AC3 changed after your approval." in move(context).message


@pytest.mark.spec056_AC1
def test_a_later_finding_does_not_take_back_an_approval(hub: Hub, context: PrContext[Hub]) -> None:
    """The first review was clean, so the approval stands in the second round."""
    hub.said[PR] = []
    approval = context.github.create_comment(PR, APPROVE, OWNER)
    reviewed(hub, 1)
    reviewed(hub, 2)
    found(hub, replace(spec_finding("S2", "open", blocking=False), round=2))
    answer_early_approvals(context, pr=PR)
    assert approval
    assert "Your approval came before" not in said(hub, PR)


@pytest.mark.spec056_AC2
def test_an_approval_given_while_a_step_runs_is_for_the_spec_before_it(
    hub: Hub, context: PrContext[Hub]
) -> None:
    """A step on the owner's computer pushes after the approval, so the old commit is noted."""

    def claude(command: list[str], env: dict[str, str]) -> str:
        """The owner approves, and then the product owner changes a criterion."""
        hub.create_comment(PR, APPROVE, OWNER)
        push(hub, "h2", {**FIRST, 3: "Changed."})
        return Claude()(command, env)

    run_step("spec-answer", PR, context, ClaudeRun(claude))
    assert f"{NOTED} h1." in said(hub, PR)
    reviewed(hub, 2)
    assert "AC3 changed after your approval." in move(context).message
