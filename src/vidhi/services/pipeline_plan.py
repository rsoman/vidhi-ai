"""Works out from GitHub what a feature should do next."""

from dataclasses import dataclass

from vidhi.core.bug_triage import RISK_QUESTION, risk_waiting
from vidhi.core.choices import answer_owed, open_choice, plan_lapse
from vidhi.core.commands import RUN_NEXT
from vidhi.core.constants import (
    NEEDS_HUMAN_LABEL,
    NEEDS_SPEC_LABEL,
    PIPELINE_LABEL,
    STUCK_LABEL,
)
from vidhi.core.context import PrContext
from vidhi.core.design_gate import design_state
from vidhi.core.gap import gap_standing
from vidhi.core.github import Comment, Issue, PipelineGitHub, PullRequest
from vidhi.core.next_step import Stop
from vidhi.core.part_findings import held, holders
from vidhi.core.parts import choices
from vidhi.core.pipeline import Move, PrState, explain_first, next_move
from vidhi.core.replan import split_runs
from vidhi.core.round_limit import LIMITED_STEPS, fix_unused
from vidhi.core.run_record import read_run_records
from vidhi.core.screens import screens_check
from vidhi.core.spec_approval import counting_approvals
from vidhi.core.spec_pr import is_spec_pr
from vidhi.core.steps import EXPLAINED_FIRST, UPDATE
from vidhi.services.choices import waiting_choices
from vidhi.services.explanations import missing_at, missing_before_review
from vidhi.services.issue_prs import issue_prs
from vidhi.services.owner_commands import load_ledger, mark_ready
from vidhi.services.plan import current_standing, plan_review_needed, waiting_revisions
from vidhi.services.plan_work import work_on
from vidhi.services.replan import listed_tests, replan_of
from vidhi.services.spec_standing import note_spec_approval, spec_standing
from vidhi.services.test_dispute import disputes_of
from vidhi.services.update_branch import conflicts

# Folders a PR may not change and still be run by the pipeline: they set what the run may do.
SETTINGS_FOLDERS = (".harness/", ".claude/")


@dataclass(frozen=True)
class Plan:
    """The next move for a feature and its PR, if it has one. dropped means its PR was closed."""

    move: Move
    pr: PullRequest | None = None
    dropped: bool = False


def plan_feature(context: PrContext[PipelineGitHub], issue: Issue, *, fresh: bool) -> Plan:
    """The next move for a feature. A PR that changes the harness's settings is not run."""
    github = context.github
    linked = issue_prs(github, issue.number)
    stop = linked.stop()
    if stop:
        return Plan(Move(None, stop))
    pr = linked.open_own
    if pr is None:
        if linked.own:
            action = "Reopen the PR, or close the issue when you do not want this any more."
            why = "Its PR is closed, so the pipeline has dropped this."
            return Plan(Move(None, Stop((action,), why)), dropped=True)
        move = first_move(context, issue, fresh=fresh)
        if fresh and move.step == "bug" and NEEDS_SPEC_LABEL in issue.labels:
            github.remove_label(issue.number, NEEDS_SPEC_LABEL)
        return Plan(move)
    github.add_labels(pr.number, [PIPELINE_LABEL])
    if fresh:
        # An earlier stop's marks, which would stop the restarted feature after one step.
        github.remove_label(pr.number, STUCK_LABEL)
        github.remove_label(pr.number, NEEDS_HUMAN_LABEL)
    note_spec_approval(context, pr=pr.number, comments=github.comments(pr.number))
    move = pr_move(context, issue, pr, fresh=fresh)
    if move.ready:
        ready = mark_ready(github, context.project, pr=pr.number, label=True)
        if ready.code:
            move = Move(None, Stop((), "The PR could not be marked ready; see the run's log."))
    return Plan(move, pr)


def look_ahead(context: PrContext[PipelineGitHub], issue: Issue, *, fresh: bool) -> Plan:
    """What plan_feature would choose, changing and saying nothing on GitHub."""
    linked = issue_prs(context.github, issue.number)
    stop = linked.stop()
    if stop:
        return Plan(Move(None, stop))
    pr = linked.open_own
    if pr:
        return Plan(pr_move(context, issue, pr, fresh=fresh, tell=False), pr)
    if linked.own:
        return Plan(Move(None), dropped=True)
    return Plan(first_move(context, issue, fresh=fresh))


def pr_move(
    context: PrContext[PipelineGitHub],
    issue: Issue,
    pr: PullRequest,
    *,
    fresh: bool,
    tell: bool = True,
) -> Move:
    """The next move for a feature with an open PR. With tell, code with no explanation is also
    named on the PR; without it nothing is written."""
    if any(path.startswith(SETTINGS_FOLDERS) for path in context.github.changed_files(pr.number)):
        action = "Review this PR yourself, then press **Merge pull request** or **Close**."
        why = "This PR changes .harness/ or .claude/, so the team does not work on it."
        return Move(None, Stop((action,), why, then="nothing"))
    state = read_state(context, issue, pr)
    move = next_move(state, fresh=fresh)
    if move.step == "review" and conflicts(context, pr.number):
        return Move(UPDATE)
    if move.step in EXPLAINED_FIRST:
        missing = _unexplained(context, pr, tell=tell)
        if missing:
            return explain_first(missing, sent_back=_sent_back(context, state, pr), fresh=fresh)
    return move


def _unexplained(context: PrContext[PipelineGitHub], pr: PullRequest, *, tell: bool) -> list[str]:
    """What has no explanation yet; only whether there is any, when nothing may be said."""
    if tell:
        return missing_before_review(context, pr.number)
    return ["code with no explanation"] if missing_at(context, pr.number, pr.head_sha) else []


def _sent_back(context: PrContext[PipelineGitHub], state: PrState, pr: PullRequest) -> bool:
    """Whether the engineer's last run was a triage that already had something to explain."""
    last = state.records[-1].fields if state.records else {}
    if last.get("step") != "triage" or last.get("outcome") != "ok":
        return False
    return missing_at(context, pr.number, str(last.get("head")))


def first_move(context: PrContext[PipelineGitHub], issue: Issue, *, fresh: bool = False) -> Move:
    """The step for an issue without a PR: the spec, or for a bug its triage then the test that
    reproduces it. A step that already ran and left no PR is not repeated until a restart."""
    records = read_run_records(
        context.github.comments(issue.number), project=context.project.id, trusted=context.trusted
    )
    done = {str(r.fields["step"]) for r in records if r.fields["outcome"] == "ok"}
    if "bug" in issue.labels:
        return _bug_move(context, issue, done, fresh)
    if "spec" in done and not fresh:
        return Move(None, Stop((), "The spec step opened no PR."), quiet=True)
    return Move("spec")


def _bug_move(
    context: PrContext[PipelineGitHub], issue: Issue, done: set[str], fresh: bool
) -> Move:
    """Triage a bug, then write a test that shows it."""
    if "bug" not in done:
        return Move("bug")
    if NEEDS_SPEC_LABEL in issue.labels:
        if fresh:
            return Move("bug")
        why = "No criterion covers this bug; see the triage comment."
        return Move(None, Stop((), why, answer="Say what the right behaviour is"))
    comments = context.github.comments(issue.number)
    if risk_waiting(
        comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    ):
        action = (
            f"Comment `{RUN_NEXT.word}` to have it fixed anyway, with anything the team should "
            "know, or close the issue to leave it as it is."
        )
        return Move(None, Stop((action,), RISK_QUESTION, then="itself"))
    if "bug-repro" in done and not fresh:
        return Move(None, Stop((), "The reproduction step opened no PR."), quiet=True)
    return Move("bug-repro")


def read_state(context: PrContext[PipelineGitHub], issue: Issue, pr: PullRequest) -> PrState:
    """Read from GitHub what choosing the next step needs."""
    github, project, approvers = context.github, context.project, context.approvers
    bug = "bug" in issue.labels or "bug" in pr.labels
    comments = github.comments(pr.number)
    design = design_state(
        comments, project=project.id, trusted=context.trusted, approvers=approvers
    )
    spec = spec_standing(context, pr=pr.number, comments=comments)
    part = choices(comments, project=project.id, trusted=context.trusted)
    findings = load_ledger(github, project, pr.number).findings
    plan = current_standing(context, pr=pr.number, comments=comments)
    # The specs are read only when the answer matters: a plan is waiting for an approval.
    waiting = plan.version is not None and not plan.approved
    screens = screens_check(pr.labels, github.label_events(pr.number), approvers)
    disputes = disputes_of(context, comments)
    gap = gap_standing(comments, project=project.id, trusted=context.trusted, approvers=approvers)
    revised = replan_of(context, pr.number, comments)
    redo = bool(revised.cut) and bool(listed_tests(github, pr.number))
    records, superseded = split_runs(
        comments, revised.cut, redo=redo, project=project.id, trusted=context.trusted
    )
    return PrState(
        replanning=revised.replanning,
        revisions=revised.revisions,
        redo_tests=redo,
        superseded=superseded,
        disputed_tests=tuple(f"{t.test} in {t.file}: {t.change}" for t in disputes.waiting),
        resume=disputes.resume,
        returned_rounds=disputes.returned + len(gap.returned_runs),
        gap_waiting=gap.waiting,
        gap_costly=gap.costly,
        gap_resume=gap.resume,
        spec_approved=spec.approved and not spec_owed(context, comments),
        spec_changes=spec.changes,
        head=pr.head_sha,
        # A label someone else changed still blocks: the gates refuse it, so design is waited for.
        screens=screens.changes_screens or bool(screens.overridden),
        design_posted=design.version is not None,
        design_approved=design.approval is not None,
        plan_posted=plan.version is not None,
        plan_approved=plan.approved,
        plan_changed=plan.lapsed,
        plan_accepted=bool(plan.accepted),
        plan_challenged=plan.challenged,
        plan_to_answer=plan.to_answer,
        plan_unclosed=plan.unclosed,
        plan_risks=plan.risks,
        plan_incomplete=bool(plan.incomplete),
        plan_questions=plan.open_questions,
        part_asking=tuple(
            f.id for f in holders(findings) if f.part_call and not f.part_call.chosen
        ),
        part_held=tuple(sorted(held(findings))),
        part_due=part.due,
        part_dropping=part.dropping,
        part_answered=part.answered,
        choices_waiting=bool(waiting_choices(context, comments)),
        answer_due=answer_owed(
            comments, project=project.id, trusted=context.trusted, approvers=approvers
        ),
        plan_work_open=work_on(context, comments) is not None,
        choice_open=open_choice(comments, project=project.id, trusted=context.trusted),
        plan_review=not waiting or plan_review_needed(github, pr.number),
        revision_waiting=bool(waiting_revisions(context, comments).waiting),
        bug=bug,
        records=records,
        findings=findings,
        unused_fix=frozenset(
            step
            for step in LIMITED_STEPS
            if fix_unused(
                comments,
                step=step,
                project=project.id,
                trusted=context.trusted,
                approvers=approvers,
                returned=disputes.returned_runs | gap.returned_runs,
            )
        ),
        spec_pr=not bug and is_spec_pr(github.changed_files(pr.number)),
    )


def spec_owed(context: PrContext[PipelineGitHub], comments: list[Comment]) -> bool:
    """Whether a criterion changed in a plan run and the spec was not approved since."""
    project, trusted = context.project.id, context.trusted
    lapse = plan_lapse(comments, project=project, trusted=trusted)
    if not lapse or work_on(context, comments):
        return False
    approvals = counting_approvals(
        comments, project=project, trusted=trusted, approvers=context.approvers
    )
    return not any(approval.id > lapse for approval in approvals)
