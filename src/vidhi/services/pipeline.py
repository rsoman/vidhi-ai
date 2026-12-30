"""Takes work into the pipeline: who may start it, and the line of waiting features."""

from dataclasses import dataclass

from vidhi.config.env import environment
from vidhi.core.commands import FIX, RUN_NEXT, is_command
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
from vidhi.core.interview import INTERVIEW
from vidhi.core.ledger import LedgerError, parse_defer, parse_ruling
from vidhi.core.markers import read_markers
from vidhi.core.next_step import Stop, for_pipeline
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.pipeline import READY, Trigger
from vidhi.core.status_comment import behind_text
from vidhi.core.team_message import after_state, starts_with_state, working, your_turn
from vidhi.services.issue_prs import moved_message
from vidhi.services.owner_commands import apply_owner_commands, load_ledger
from vidhi.services.pipeline_plan import plan_feature
from vidhi.services.plan import refused_plan_comment
from vidhi.services.sign_in import run_sign_in
from vidhi.services.spec_standing import note_spec_approval
from vidhi.services.status_comment import show
from vidhi.services.team_post import post_team
from vidhi.services.test_dispute import nothing_disputed

# Marks the harness's "queued" comment; {project} is the project's id.
QUEUED_MARKER = "<!-- harness-pipeline v1 project={project} state=queued -->"
PIPELINE_OFF = (
    "The pipeline is off, so nothing started. Set the repository variable `VIDHI_PIPELINE` to "
    "`on` to start it."
)
NOT_STARTED = (
    "The pipeline did not start this, so there is nothing to carry on. To start it, label the "
    "issue `ready`."
)


@dataclass
class Accepted:
    """What one event led to: the lines to print, and whether a feature now waits to run."""

    outcome: Outcome
    queued: bool = False


def accept(
    context: PrContext[PipelineGitHub], trigger: Trigger, *, enabled: bool = True
) -> Accepted:
    """Act on one event: queue the feature, or answer and do nothing. No Claude
    work happens here.
    """
    # Said before any label or record changes, to someone who could have started the work.
    if enabled and trigger.comment.author in context.approvers:
        problem = run_sign_in(environment()).problem
        if problem:
            return _reply(context, trigger.number, problem)
    if trigger.kind == "ready":
        return _accept_ready(context, trigger)
    if trigger.kind == "next" or is_command(trigger.comment.body, FIX.word):
        return _accept_next(context, trigger, enabled=enabled)
    if parse_defer(trigger.comment.body):
        return _accept_defer(context, trigger, enabled=enabled)
    return _accept_gate(context, trigger)


def _accept_ready(context: PrContext[PipelineGitHub], trigger: Trigger) -> Accepted:
    """An issue was labelled ready: queue it if an approver did it, else note it on the issue."""
    github, login = context.github, trigger.comment.author
    issue = github.issue(trigger.number)
    outcome = Outcome()
    if issue.state != "open":
        outcome.say(f"Issue {issue.number} is closed.")
        return Accepted(outcome)
    if INTERVIEW in issue.labels:
        # The interview's own run takes the label off and says why.
        outcome.say(f"Issue {issue.number} is still in its interview.")
        return Accepted(outcome)
    if login not in context.approvers:
        text = f"The ready label from {login} started nothing: only an approver may."
        post_team(context.github, issue.number, your_turn(text))
        return Accepted(outcome)
    return _enqueue(context, issue)


def _accept_defer(
    context: PrContext[PipelineGitHub], trigger: Trigger, *, enabled: bool
) -> Accepted:
    """Put findings off on any open PR of this repository, and queue a feature that waited."""
    github, pr = context.github, trigger.number
    state = github.pull_request(pr)
    outcome = Outcome()
    if state.state != "open" or state.head_repo != state.base_repo:
        return Accepted(outcome)
    try:
        before = load_ledger(github, context.project, pr)
    except LedgerError:
        # Applying the command says on the PR what is wrong with the findings list.
        before = None
    applied = apply_owner_commands(context, pr=pr)
    outcome.include(applied)
    if applied.code:
        return _not_applied(context, pr, applied)
    # A request that changed nothing was answered, and starts no work.
    if not enabled or load_ledger(github, context.project, pr) == before:
        return Accepted(outcome)
    accepted = _accept_gate(context, trigger)
    outcome.include(accepted.outcome)
    return Accepted(outcome, accepted.queued)


def _accept_gate(context: PrContext[PipelineGitHub], trigger: Trigger) -> Accepted:
    """An approver's comment on a PR queues its feature again, if the pipeline started it."""
    github, pr = context.github, trigger.number
    state = github.pull_request(pr)
    number = github.issue_closed_by(pr)
    outcome = Outcome()
    if number is None or state.state != "open" or state.head_repo != state.base_repo:
        return Accepted(outcome)
    issue = github.issue(number)
    if issue.state != "open" or PIPELINE_LABEL not in issue.labels:
        outcome.say(f"PR {pr} is not the pipeline's.")
        approved = is_approver_comment(trigger.comment, context.approvers)
        why = moved_message(context, pr) if approved else ""
        return _reply(context, pr, why) if why else Accepted(outcome)
    if nothing_disputed(context, trigger.number, trigger.comment):
        return Accepted(outcome)
    if refused_plan_comment(context, pr, trigger.comment):
        return Accepted(outcome)
    ruling = parse_ruling(trigger.comment.body)
    if ruling is not None:
        applied = apply_owner_commands(context, pr=pr)
        outcome.include(applied)
        if applied.code:
            return _not_applied(context, pr, applied)
    if not is_approver_comment(trigger.comment, context.approvers):
        return Accepted(outcome)
    # Noted now, because the team may push to the PR before the next step starts.
    note_spec_approval(context, pr=pr, comments=github.comments(pr))
    if (ruling or parse_defer(trigger.comment.body)) and load_ledger(
        github, context.project, pr
    ).undecided():
        outcome.say("The owner still has findings to decide; the work waits for all of them.")
        return Accepted(outcome)
    github.remove_label(pr, STUCK_LABEL)
    accepted = _enqueue(context, issue)
    outcome.include(accepted.outcome)
    return Accepted(outcome, accepted.queued)


def _accept_next(
    context: PrContext[PipelineGitHub], trigger: Trigger, *, enabled: bool
) -> Accepted:
    """Carry on a stopped feature if an approver asks with /run-next or /fix and there is a step
    to run, else say why not in one reply."""
    number, comment = trigger.number, trigger.comment
    fixing = is_command(comment.body, FIX.word)
    word = FIX.word if fixing else RUN_NEXT.word
    lead = f"`{FIX.word}` started nothing. " if fixing else ""
    by_hand = f" To run it on your computer, run `/vidhi:run {number}`." if fixing else ""
    if not is_approver_comment(comment, context.approvers):
        why = not_approver_reason(comment)
        return _reply(context, number, f"{lead}`{word}` from {comment.author} was ignored: {why}.")
    if not enabled:
        return _reply(context, number, f"{lead}{PIPELINE_OFF}{by_hand}")
    issue = _feature(context, trigger)
    if issue is None:
        why = moved_message(context, number) if trigger.on_pr else ""
        return _reply(context, number, why or f"{lead}{NOT_STARTED}{by_hand}")
    counts = " It counts for the next run that starts." if fixing else ""
    if RUNNING_LABEL in issue.labels:
        text = f"{lead}Feature {issue.number} is already running.{counts}"
        return _reply(context, number, working(text))
    if QUEUED_LABEL in issue.labels and _queued_at(context, issue):
        message = f"{lead}Feature {issue.number} is already waiting its turn.{counts}"
        waiting = _reply(context, number, working(message))
        # Say it waits, so that a queue nothing is working starts again.
        return Accepted(waiting.outcome, queued=True)
    refused = _apply_commands(context, issue)
    if refused.code:
        return _not_applied(context, number, refused)
    plan = plan_feature(context, issue, fresh=True)
    message = after_state(plan.move.message, lead.strip()) if fixing else plan.move.message
    if plan.dropped:
        return _reply(context, number, message)
    if not plan.move.step:
        return _reply(context, plan.pr.number if plan.pr else number, message)
    return _enqueue(context, issue)


def _feature(context: PrContext[PipelineGitHub], trigger: Trigger) -> Issue | None:
    """The open pipeline issue the comment is about, or None when the pipeline did not start it."""
    github, number = context.github, trigger.number
    if trigger.on_pr:
        pr = github.pull_request(number)
        linked = github.issue_closed_by(number)
        if linked is None or pr.state != "open" or pr.head_repo != pr.base_repo:
            return None
        number = linked
    issue = github.issue(number)
    return issue if issue.state == "open" and PIPELINE_LABEL in issue.labels else None


def _apply_commands(context: PrContext[PipelineGitHub], issue: Issue) -> Outcome:
    """Apply the owner's waiting commands, such as block, to the feature's open PR, so the next
    step is chosen with them in effect."""
    outcome = Outcome()
    for pr in context.github.pulls_closing(issue.number):
        if pr.state == "open" and pr.head_repo == pr.base_repo:
            applied = apply_owner_commands(context, pr=pr.number)
            outcome.include(applied)
            outcome.code = outcome.code or applied.code
    return outcome


def _reply(context: PrContext[PipelineGitHub], number: int, message: str) -> Accepted:
    """Answer on the issue or PR and start nothing."""
    state = message if starts_with_state(message) else your_turn(message)
    post_team(context.github, number, state)
    outcome = Outcome()
    outcome.say(message)
    return Accepted(outcome)


def _not_applied(context: PrContext[PipelineGitHub], number: int, refused: Outcome) -> Accepted:
    """Tell the owner that a command could not be saved, and start nothing."""
    why = "\n".join(line.text for line in refused.lines if line.error)
    answer = _reply(context, number, for_pipeline(Stop((), why)))
    answer.outcome.include(refused)
    answer.outcome.code = refused.code
    return answer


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
    state = working
    if halted:
        note = f"Queued. The pipeline is halted; see #{halted[0]}, which says what to do."
        state = your_turn
    elif running:
        note = f"Queued behind #{running[0]}."
    else:
        note = "Queued; it starts next."
    marker = QUEUED_MARKER.format(project=context.project.id)
    post_team(context.github, number, state(f"{note}\n{marker}"))
    show(context, number, None, behind_text(running[0] if running else None), outcome)
    outcome.say(f"Feature {number}: {note}")
    return Accepted(outcome, queued=True)


def queue(context: PrContext[PipelineGitHub]) -> list[Issue]:
    """The waiting features, oldest first. A label alone queues nothing."""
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
