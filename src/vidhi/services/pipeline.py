"""Taking work into the pipeline: who may start it, and the queue of waiting features.

A feature is known by its issue. Its place in the queue is the harness's comment that queued it
(comment ids only grow, so they give the order), and labels on the issue show its state.
"""

from dataclasses import dataclass

from vidhi.core.commands import REVISE_PLAN, is_command
from vidhi.core.constants import (
    HALTED_LABEL,
    NEEDS_HUMAN_LABEL,
    PIPELINE_LABEL,
    QUEUED_LABEL,
    RUNNING_LABEL,
    STUCK_LABEL,
)
from vidhi.core.context import PrContext
from vidhi.core.github import Issue, PipelineGitHub
from vidhi.core.ledger import parse_ruling
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment
from vidhi.core.pipeline import READY, Trigger
from vidhi.services.owner_commands import apply_owner_commands, load_ledger
from vidhi.services.plan import reply_to_refused_revisions

# Marks the harness's "queued" comment; {project} is the project's id.
QUEUED_MARKER = "<!-- harness-pipeline v1 project={project} state=queued -->"


@dataclass
class Accepted:
    """What one event led to: the lines to print, and whether a feature now waits to run."""

    outcome: Outcome
    queued: bool = False


def accept(context: PrContext[PipelineGitHub], trigger: Trigger) -> Accepted:
    """Act on one event: queue the feature it starts or continues, or answer and do nothing.

    No Claude work happens here.
    """
    if trigger.kind == "ready":
        return _accept_ready(context, trigger)
    return _accept_gate(context, trigger)


def _accept_ready(context: PrContext[PipelineGitHub], trigger: Trigger) -> Accepted:
    """An issue was labelled ready: queue it if an approver did it, else note it on the issue."""
    github, login = context.github, trigger.comment.author
    issue = github.issue(trigger.number)
    outcome = Outcome()
    if issue.state != "open":
        outcome.say(f"Issue {issue.number} is closed.")
        return Accepted(outcome)
    if login not in context.approvers:
        github.create_comment(
            issue.number,
            f"The ready label from {login} started nothing: only an approver can start the "
            "pipeline.",
        )
        return Accepted(outcome)
    return _enqueue(context, issue)


def _accept_gate(context: PrContext[PipelineGitHub], trigger: Trigger) -> Accepted:
    """A gate comment on a PR: queue its feature again, if the pipeline started that feature.

    How:
    1. find the issue the PR closes; a PR from a fork, a closed PR or an issue the pipeline never
       started is ignored;
    2. a ruling is applied (and answered, whoever wrote it) at once; while any dispute is left
       open nothing starts, so all upheld findings are fixed in one round;
    3. only an approver's own comment queues, and it takes the stuck label off.
    """
    github, pr = context.github, trigger.number
    state = github.pull_request(pr)
    number = github.issue_closed_by(pr)
    outcome = Outcome()
    if number is None or state.state != "open" or state.head_repo != state.base_repo:
        return Accepted(outcome)
    issue = github.issue(number)
    if issue.state != "open" or PIPELINE_LABEL not in issue.labels:
        outcome.say(f"PR {pr} is not the pipeline's.")
        return Accepted(outcome)
    if is_command(trigger.comment.body, REVISE_PLAN.word):
        revisions = reply_to_refused_revisions(context, pr=pr, comments=github.comments(pr))
        if trigger.comment.id not in {comment.id for comment in revisions.waiting}:
            return Accepted(outcome)
    ruling = parse_ruling(trigger.comment.body)
    if ruling is not None:
        applied = apply_owner_commands(context, pr=pr)
        outcome.include(applied)
        if applied.code:
            outcome.code = applied.code
            return Accepted(outcome)
    if not is_approver_comment(trigger.comment, context.approvers):
        return Accepted(outcome)
    if ruling is not None and load_ledger(github, context.project, pr).disputed_ids():
        outcome.say("Disputes are still open; the fix round waits for all of them.")
        return Accepted(outcome)
    github.remove_label(pr, STUCK_LABEL)
    accepted = _enqueue(context, issue)
    outcome.include(accepted.outcome)
    return Accepted(outcome, accepted.queued)


def _enqueue(context: PrContext[PipelineGitHub], issue: Issue) -> Accepted:
    """Put the feature in the queue, clearing an earlier stop, and say what it waits behind."""
    github, number = context.github, issue.number
    outcome = Outcome()
    if RUNNING_LABEL in issue.labels:
        outcome.say(f"Feature {number} is already running.")
        return Accepted(outcome)
    if QUEUED_LABEL in issue.labels and _queued_at(context, issue):
        # Still waiting: say so to the caller, so a queue that nothing is working starts again.
        outcome.say(f"Feature {number} is already queued.")
        return Accepted(outcome, queued=True)
    github.remove_label(number, NEEDS_HUMAN_LABEL)
    github.remove_label(number, HALTED_LABEL)
    github.add_labels(number, [PIPELINE_LABEL, QUEUED_LABEL])
    running = [other.number for other in github.labeled_issues(RUNNING_LABEL)]
    halted = [other.number for other in github.labeled_issues(HALTED_LABEL)]
    if halted:
        note = f"Queued. The pipeline is halted; see #{halted[0]}."
    elif running:
        note = f"Queued behind #{running[0]}."
    else:
        note = "Queued; it starts next."
    marker = QUEUED_MARKER.format(project=context.project.id)
    github.create_comment(number, f"{note}\n{marker}")
    outcome.say(f"Feature {number}: {note}")
    return Accepted(outcome, queued=True)


def queue(context: PrContext[PipelineGitHub]) -> list[Issue]:
    """The waiting features, the one queued first at the front. Closed issues are not listed.

    A label alone queues nothing, because more people and the team can add one: the harness must
    have queued the issue, and an approver must have labelled it ready at some time.
    """
    waiting = [
        (at, issue)
        for issue in context.github.labeled_issues(QUEUED_LABEL)
        if (at := _queued_at(context, issue)) and _started_by_approver(context, issue)
    ]
    return [issue for _, issue in sorted(waiting, key=lambda pair: pair[0])]


def _queued_at(context: PrContext[PipelineGitHub], issue: Issue) -> int:
    """The id of the latest trusted queued comment on the issue, 0 when there is none."""
    ids = [
        comment.id
        for comment in context.github.comments(issue.number)
        if comment.author in context.trusted
        and read_markers(comment.body, kind="pipeline", project=context.project.id)
    ]
    return max(ids, default=0)


def _started_by_approver(context: PrContext[PipelineGitHub], issue: Issue) -> bool:
    """Whether an approver ever put the ready label on the issue, from its label history."""
    return any(
        event.action == "labeled" and event.label == READY and event.actor in context.approvers
        for event in context.github.label_events(issue.number)
    )
