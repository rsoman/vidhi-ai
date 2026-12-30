"""What happens on the PR just before and just after a step runs: the gates with their replies and
pins, and the checks on what the step produced.
"""

from dataclasses import replace
from pathlib import Path

from vidhi.adapters.git import commit_id
from vidhi.core.constants import APPROVED_PLAN_VARIABLE, CONFLICTS_VARIABLE
from vidhi.core.next_step import Stop, for_computer
from vidhi.core.outcome import Outcome
from vidhi.core.plan_gate import PLAN_STEP
from vidhi.core.run_record import read_run_records
from vidhi.core.spec_approval import approve_again
from vidhi.core.spec_pr import SPEC_REVIEW, SPEC_STEPS
from vidhi.core.step_approval import first_finished
from vidhi.core.step_result import RESULT_STEPS
from vidhi.core.steps import (
    CHOICE_CHALLENGE,
    CODE_STEPS,
    DESIGN_APPROVAL_STEPS,
    EXPLAINED_FIRST,
    ISSUE_STEPS,
    PLAN_APPROVAL_STEPS,
    PLAN_CHALLENGE,
    PUSH_STEPS,
    STARTING_STEPS,
    UPDATE,
)
from vidhi.services.answer_check import TRIAGE_QUESTIONS, check_answers
from vidhi.services.choices import close_choice_challenge, waiting_choices
from vidhi.services.design_comments import pin_approved_design, reply_to_empty_approvals
from vidhi.services.early_spec_approval import answer_early_approvals
from vidhi.services.explanations import missing_before_review, report_pushed
from vidhi.services.gates import GateInput, gate_refusal
from vidhi.services.issue_prs import issue_prs
from vidhi.services.new_tests import check_new_tests, show_red_output
from vidhi.services.owner_commands import load_ledger
from vidhi.services.part_plan import files_of_a_drop, part_choices
from vidhi.services.plan import (
    announce_reopening,
    check_plan,
    current_standing,
    mark_revisions_answered,
    pin_approved_plan,
    plan_review_needed,
    reply_to_early_approvals,
    reply_to_empty_plan_approvals,
    reply_to_refused_revisions,
    waiting_revisions,
)
from vidhi.services.plan_asking import check_asking
from vidhi.services.plan_challenge import Before, close_challenge
from vidhi.services.plan_problem import reported_problem
from vidhi.services.plan_refusal import note_half_plan, plan_files_differ
from vidhi.services.plan_work import note_changed_criteria, start_work
from vidhi.services.risks import reply_to_ignored_approvals
from vidhi.services.self_check import before_code, check_self_check
from vidhi.services.spec_gate import changing_spec
from vidhi.services.spec_standing import note_late_approval, note_spec_approval, spec_standing
from vidhi.services.step_result import Ended, before_result, check_result
from vidhi.services.update_branch import Merge, check_merge, start_merge

CHECKOUT_DIFFERS = (
    "The plan challenge waits: the plan files in your checkout differ from the PR's latest "
    "commit. Push or pull first."
)


def pass_gates(gate: GateInput) -> str | None:
    """Check the step's gates, and post the replies and records that go with them. A walkthrough
    only explains, so it waits for nothing."""
    if gate.step == "walkthrough":
        return None
    if gate.step in DESIGN_APPROVAL_STEPS:
        reply_to_empty_approvals(gate.context, pr=gate.pr, comments=gate.comments)
    if gate.step in PLAN_APPROVAL_STEPS:
        reply_to_empty_plan_approvals(gate.context, pr=gate.pr, comments=gate.comments)
        pin_approved_plan(gate.context, pr=gate.pr, comments=gate.comments)
        comments = gate.context.github.comments(gate.pr)
        reply_to_early_approvals(gate.context, pr=gate.pr, comments=comments)
        reply_to_refused_revisions(gate.context, pr=gate.pr, comments=comments)
        reply_to_ignored_approvals(gate.context, pr=gate.pr, comments=comments)
    if gate.step == PLAN_STEP:
        announce_reopening(gate.context, pr=gate.pr)
    if gate.step in ISSUE_STEPS:
        return _shared_refusal(gate) or gate_refusal(gate)
    note_spec_approval(gate.context, pr=gate.pr, comments=gate.comments)
    changes = spec_standing(
        gate.context, pr=gate.pr, comments=gate.context.github.comments(gate.pr)
    ).changes
    if (
        changes
        and gate.step not in SPEC_STEPS
        and not (gate.step == PLAN_STEP and changing_spec(gate))
    ):
        return for_computer(_approve_again(gate, changes), gate.pr)
    refusal = gate_refusal(gate)
    if refusal is None and gate.step in EXPLAINED_FIRST:
        missing = missing_before_review(gate.context, gate.pr)
        if missing:
            lines = "\n".join(missing)
            return f"The {gate.step} step waits until the engineer has explained this:\n{lines}"
    if refusal is None and gate.step == "tests":
        pin_approved_design(gate.context, pr=gate.pr, comments=gate.comments)
    return refusal


def _shared_refusal(gate: GateInput) -> str | None:
    """Why no work may start on an issue whose open PR belongs to a lower one, or None."""
    if gate.step not in STARTING_STEPS:
        return None
    stop = issue_prs(gate.context.github, gate.pr).stop()
    return f"{stop.why} {' '.join(stop.actions)}" if stop else None


def _approve_again(gate: GateInput, changes: str) -> Stop:
    """The stop for changed criteria, which also says when the approved plan stays."""
    context = gate.context
    comments = context.github.comments(gate.pr)
    plan = current_standing(context, pr=gate.pr, comments=comments)
    finished = first_finished(
        comments, step="tests", project=context.project.id, trusted=context.trusted
    )
    tested = finished is not None
    approved = plan.approved or (tested and bool(plan.accepted))
    return approve_again(changes, plan_approved=approved, tested=tested)


def _lock_plan(gate: GateInput, env: dict[str, str]) -> None:
    """Name the approved plan for the tests step, so it cannot push a change to it."""
    context = gate.context
    if not plan_review_needed(context.github, gate.pr):
        return
    comments = context.github.comments(gate.pr)
    record = current_standing(context, pr=gate.pr, comments=comments).record
    if record:
        env[APPROVED_PLAN_VARIABLE] = gate.head


def look_before(gate: GateInput, repo: Path | None, env: dict[str, str]) -> Before:
    """Remember what the checks after the step compare with. A bug's first test is shown
    on the PR before it is checked, and the update step's merge is started."""
    if gate.step == UPDATE:
        return _start_update(gate, repo, env)
    _show_first_test(gate, repo)
    _open_for_spec_change(gate, repo, env)
    last_comment = max((c.id for c in gate.comments), default=0)
    if gate.step == "tests":
        _lock_plan(gate, env)
        return Before(last_comment=last_comment)
    if gate.step == PLAN_CHALLENGE and repo and plan_files_differ(gate.context, gate.pr, repo):
        return Before(refusal=CHECKOUT_DIFFERS)
    if gate.step in RESULT_STEPS:
        before = before_result(gate, repo)
        if gate.step == PLAN_STEP and repo:
            return replace(before, commit=commit_id(repo, "HEAD"))
        return before
    if gate.step in CODE_STEPS | {"triage"} and repo:
        return before_code(gate.context, gate.pr, step=gate.step, comments=gate.comments)
    if gate.step == "bug":
        return Before(last_comment=max((c.id for c in gate.comments), default=0))
    if gate.step == CHOICE_CHALLENGE:
        return Before(last_comment=max((c.id for c in gate.comments), default=0))
    if gate.step == PLAN_CHALLENGE:
        findings = load_ledger(gate.context.github, gate.context.project, gate.pr)
        return Before(findings=findings, last_comment=max(c.id for c in gate.comments))
    return Before()


def _start_update(gate: GateInput, repo: Path | None, env: dict[str, str]) -> Before:
    """Start the merge and tell the run which files it may also write."""
    if repo is None:
        return Before(merge=Merge(refusal="The update step needs a checkout of the project."))
    merge = start_merge(gate.context, gate.pr, repo, env)
    env[CONFLICTS_VARIABLE] = "\n".join(merge.files)
    return Before(merge=merge)


def _open_for_spec_change(gate: GateInput, repo: Path | None, env: dict[str, str]) -> None:
    """Let a plan run with a reason to change the spec write it and the product pages."""
    if gate.step != PLAN_STEP:
        return
    if repo:
        dropping = part_choices(gate.context, gate.context.github.comments(gate.pr)).dropping
        start_work(gate.context, gate.pr, repo, dropping=dropping)
    opened = files_of_a_drop(gate.context, gate.pr)
    if opened:
        env[CONFLICTS_VARIABLE] = "\n".join(opened)


def _show_first_test(gate: GateInput, repo: Path | None) -> None:
    """Before a bug's test is checked, show on the PR how it fails."""
    # By hand, the checkout may still be on another branch, where the test is missing.
    head = gate.context.github.pull_request(gate.pr).head_sha if gate.step == "bug-check" else ""
    if head and repo and commit_id(repo, "HEAD") == head:
        show_red_output(gate.context, gate.pr, repo)


def check_after(gate: GateInput, repo: Path | None, before: Before, ended: Ended) -> Outcome | None:
    """Check what the step left behind, and say which code the engineer pushed is not explained.
    None when there is nothing to report."""
    finished = ended.finished
    _note_criteria(gate, repo)
    if gate.head:
        note_late_approval(gate.context, pr=gate.pr, before=gate.comments, head=gate.head)
    if gate.step == "tests":
        problem = reported_problem(gate.context, gate.pr, since=before.last_comment)
        if problem:
            return problem
    if finished and gate.step in RESULT_STEPS:
        missing = check_result(gate, repo, before, ended)
        if missing:
            _note_half_plan(gate, repo, before)
            return missing
    if gate.step == UPDATE and repo and before.merge:
        return check_merge(gate.context, gate.pr, repo, before.merge, finished=finished)
    if not finished:
        _note_half_plan(gate, repo, before)
    checked = _check_step(gate, repo, before, finished=finished)
    if finished and repo and gate.step in PUSH_STEPS:
        report_pushed(gate.context, gate.pr, repo)
    return checked


def _note_half_plan(gate: GateInput, repo: Path | None, before: Before) -> None:
    """A plan step that is not done may have left a plan with parts missing."""
    if gate.step == PLAN_STEP and repo:
        note_half_plan(gate.context, gate.pr, repo, before=before.commit)


def _check_step(
    gate: GateInput, repo: Path | None, before: Before, *, finished: bool
) -> Outcome | None:
    """The step's own check; None when there is nothing to check. A plan
    challenge, a build and a fix can leave something to clean up when Claude did not finish."""
    if gate.step in (PLAN_CHALLENGE, CHOICE_CHALLENGE):
        return _close_challenge(gate, before, finished=finished)
    if gate.step in CODE_STEPS and repo:
        return check_self_check(gate.context, gate.pr, repo, before=before, finished=finished)
    if not finished:
        return None
    if gate.step == "bug":
        last = before.last_comment
        return check_answers(gate.context, gate.pr, TRIAGE_QUESTIONS, last_comment=last)
    if repo is None:
        return None
    if gate.step == "tests":
        return check_new_tests(gate.context, gate.pr, repo)
    if gate.step == "triage" and commit_id(repo, "HEAD") != before.commit:
        # Once the code is built, its tests pass and there is no failing output to show.
        if not _is_built(gate):
            show_red_output(gate.context, gate.pr, repo)
        return None
    if gate.step == PLAN_STEP:
        check = check_asking if _asked_choices(gate, before) else check_plan
        return check(gate.context, gate.pr, repo, before=before.commit)
    return None


def _close_challenge(gate: GateInput, before: Before, *, finished: bool) -> Outcome | None:
    """Check what the lead engineer wrote about the plan or its choices."""
    if gate.step == PLAN_CHALLENGE:
        return close_challenge(gate.context, gate.pr, before=before, finished=finished)
    return close_choice_challenge(
        gate.context, gate.pr, last_comment=before.last_comment, finished=finished
    )


def _note_criteria(gate: GateInput, repo: Path | None) -> None:
    """Say when a plan run changed a criterion, however it ended."""
    if gate.step == PLAN_STEP and repo:
        note_changed_criteria(gate.context, gate.pr, repo)


def _asked_choices(gate: GateInput, before: Before) -> bool:
    """Whether this plan run kept choices back instead of finishing the plan."""
    kept = waiting_choices(gate.context, gate.context.github.comments(gate.pr))
    return any(one.comment > before.last_comment for one in kept)


def _is_built(gate: GateInput) -> bool:
    """Whether the code was already written before this step."""
    context = gate.context
    runs = read_run_records(gate.comments, project=context.project.id, trusted=context.trusted)
    return any(r.fields["step"] == "implement" and r.fields["outcome"] == "ok" for r in runs)


def answer_after(gate: GateInput, checked: Outcome | None) -> None:
    """After a run that finished and passed its checks, answer the owner's comments it settled:
    requests to revise the plan, or spec approvals that came before QA's review ended."""
    if checked and checked.code:
        return
    kept = waiting_choices(gate.context, gate.context.github.comments(gate.pr))
    # A run that only asked choices has not answered anything yet.
    if gate.step == PLAN_STEP and not kept:
        waiting = waiting_revisions(gate.context, gate.comments).waiting
        mark_revisions_answered(gate.context, pr=gate.pr, waiting=waiting)
    if gate.step == SPEC_REVIEW:
        answer_early_approvals(gate.context, pr=gate.pr)
