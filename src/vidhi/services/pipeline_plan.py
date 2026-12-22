"""What a pipeline feature should do next, read from GitHub.

It finds the feature's PR, gathers what is already on it (approvals, design, run records,
findings, walkthroughs) and asks vidhi.core.pipeline for the next move.
"""

from dataclasses import dataclass

from vidhi.core.commands import APPROVE_SPEC, FIX, is_command
from vidhi.core.constants import (
    NEEDS_HUMAN_LABEL,
    NEEDS_SPEC_LABEL,
    PIPELINE_LABEL,
    STUCK_LABEL,
)
from vidhi.core.context import PrContext
from vidhi.core.design_gate import design_state
from vidhi.core.github import Issue, PipelineGitHub, PullRequest
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment
from vidhi.core.pipeline import Move, PrState, next_move
from vidhi.core.plan_gate import plan_state
from vidhi.core.run_record import read_run_records
from vidhi.core.screens import screens_check
from vidhi.core.spec_pr import is_spec_pr
from vidhi.services.owner_commands import load_ledger, mark_ready
from vidhi.services.plan import plan_review_needed, waiting_revisions

# Folders a PR may not change and still be run by the pipeline: they set what the run may do.
SETTINGS_FOLDERS = (".harness/", ".claude/")
RESTART = "To restart, remove the ready label from the issue and add it again."


@dataclass(frozen=True)
class Plan:
    """The next move for a feature and its PR, if it has one. dropped means its PR was closed."""

    move: Move
    pr: PullRequest | None = None
    dropped: bool = False


def plan_feature(context: PrContext[PipelineGitHub], issue: Issue, *, fresh: bool) -> Plan:
    """The next move for a feature.

    With no PR yet the step runs on the issue: bug or spec. A PR gets the pipeline's label, and
    one that changes the harness's own settings is not run.
    """
    github = context.github
    # A fork's PR is never the feature's, whatever its description says.
    linked = [p for p in github.pulls_closing(issue.number) if p.head_repo == p.base_repo]
    pr = next((p for p in linked if p.state == "open"), None)
    if pr is None:
        if linked:
            return Plan(Move(None), dropped=True)
        return Plan(_first_move(context, issue, fresh))
    github.add_labels(pr.number, [PIPELINE_LABEL])
    if fresh:
        # An earlier stop's marks, which would stop the restarted feature after one step.
        github.remove_label(pr.number, STUCK_LABEL)
        github.remove_label(pr.number, NEEDS_HUMAN_LABEL)
    if any(path.startswith(SETTINGS_FOLDERS) for path in github.changed_files(pr.number)):
        message = "This PR changes .harness/ or .claude/, so the pipeline will not run it."
        return Plan(Move(None, f"{message} Run its steps by hand."), pr)
    move = next_move(_state(context, issue, pr), fresh=fresh)
    if move.ready:
        ready = mark_ready(github, context.project, pr=pr.number, label=True)
        if ready.code:
            move = Move(None, "The PR could not be marked ready; see the run's log.")
    return Plan(move, pr)


def _first_move(context: PrContext[PipelineGitHub], issue: Issue, fresh: bool) -> Move:
    """The step for an issue without a PR: the spec, or for a bug its triage then the test that
    reproduces it. A step that already ran and left no PR is not repeated until a restart."""
    records = read_run_records(
        context.github.comments(issue.number), project=context.project.id, trusted=context.trusted
    )
    done = {str(r.fields["step"]) for r in records if r.fields["outcome"] == "ok"}
    if "bug" in issue.labels:
        return _bug_move(context, issue, done, fresh)
    if "spec" in done and not fresh:
        return Move(None, f"The spec step opened no PR. Read its comment here. {RESTART}")
    return Move("spec")


def _bug_move(
    context: PrContext[PipelineGitHub], issue: Issue, done: set[str], fresh: bool
) -> Move:
    """Triage a bug, then write its reproduction.

    A bug no criterion covers stops after triage; a restart triages it again, because the owner
    may have added the criterion since.
    """
    if "bug" not in done:
        return Move("bug")
    if NEEDS_SPEC_LABEL in issue.labels:
        if fresh:
            context.github.remove_label(issue.number, NEEDS_SPEC_LABEL)
            return Move("bug")
        return Move(
            None,
            "No criterion covers this bug, so a spec has to say what is right first. See the "
            f"triage comment. {RESTART}",
        )
    if "bug-repro" in done and not fresh:
        return Move(None, f"The reproduction step opened no PR. Read its comment here. {RESTART}")
    return Move("bug-repro")


def _state(context: PrContext[PipelineGitHub], issue: Issue, pr: PullRequest) -> PrState:
    """Read from GitHub what choosing the next step needs."""
    github, project, approvers = context.github, context.project, context.approvers
    bug = "bug" in issue.labels or "bug" in pr.labels
    comments = github.comments(pr.number)
    design = design_state(
        comments, project=project.id, trusted=context.trusted, approvers=approvers
    )
    plan = plan_state(comments, project=project.id, trusted=context.trusted, approvers=approvers)
    # The specs are read only when the answer matters: a plan is waiting for an approval.
    waiting = plan.version is not None and plan.approval is None
    own = [c for c in comments if is_approver_comment(c, approvers)]
    screens = screens_check(pr.labels, github.label_events(pr.number), approvers)
    walkthroughs = frozenset(
        str(marker.fields["head"])
        for c in comments
        if c.author in context.trusted
        for marker in read_markers(c.body, kind="walkthrough", project=project.id)
    )
    return PrState(
        spec_approved=any(is_command(c.body, APPROVE_SPEC.word) for c in own),
        head=pr.head_sha,
        # A label someone else changed still blocks: the gates refuse it, so design is waited for.
        screens=screens.changes_screens or bool(screens.overridden),
        design_posted=design.version is not None,
        design_approved=design.approval is not None,
        plan_posted=plan.version is not None,
        plan_approved=plan.approval is not None,
        plan_review=not waiting or plan_review_needed(github, pr.number),
        revision_waiting=bool(waiting_revisions(context, comments).waiting),
        bug=bug,
        records=read_run_records(comments, project=project.id, trusted=context.trusted),
        findings=load_ledger(github, project, pr.number).findings,
        walkthrough_heads=walkthroughs,
        fixes=sum(1 for c in own if c.body.strip() == FIX.word),
        spec_pr=not bug and is_spec_pr(github.changed_files(pr.number)),
    )
