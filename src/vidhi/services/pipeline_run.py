"""One pipeline run: take a feature, run its next step, then carry on or stop.

`claim` decides everything that needs no Claude work; `run_claimed` runs the one step through
run_step, exactly as `harness-step` does by hand. The caller lets only one of these happen at a
time, which is what makes "one feature at a time" hold.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from vidhi.adapters.claude_cli import Claude, ClaudeOutput, result_message
from vidhi.core.constants import (
    HALTED_LABEL,
    NEEDS_HUMAN_LABEL,
    PIPELINE_LABEL,
    QUEUED_LABEL,
    RUNNING_LABEL,
    STUCK_LABEL,
)
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, Issue, PipelineGitHub
from vidhi.core.ledger import LedgerError
from vidhi.core.outcome import Outcome
from vidhi.core.pipeline import Move
from vidhi.core.run_record import outcome_of
from vidhi.services.pipeline import queue
from vidhi.services.pipeline_plan import RESTART, plan_feature
from vidhi.services.run_step import ClaudeRun, run_step

# The most runs that follow one another without the owner doing anything: a last backstop against
# a loop that spends the subscription.
MAX_HOPS = 20
# What Claude says when it will take no more work: a refused token or a reached limit. Inferred
# from Claude Code's messages, not a documented contract.
NO_MORE_WORK = re.compile(
    r"invalid api key|oauth token|authentication_error|failed to authenticate|run /login"
    r"|usage limit|hit your (?:[\w-]+ )?limit|limit reached|rate_limit_error",
    re.IGNORECASE,
)

# Starts the next run: the feature to continue (0 for the next one waiting) and the hop count.
Dispatch = Callable[[int, int], None]


@dataclass
class Claim:
    """What a run took on. feature is 0 when there is nothing to run.

    pr is None while the feature has no PR yet; ref is the branch to check out.
    """

    outcome: Outcome = field(default_factory=Outcome)
    feature: int = 0
    pr: int | None = None
    step: str = ""
    ref: str = ""
    hops: int = 0


# Exempt from the argument limit: each is a separate thing the workflow decides, named at the call.
def claim(  # noqa: PLR0913
    context: PrContext[PipelineGitHub],
    feature: int,
    *,
    hops: int,
    dispatch: Dispatch,
    enabled: bool = True,
    on_taken: Callable[[int], None] = lambda _feature: None,
) -> Claim:
    """Take the feature this run works on and its step, or release what cannot go on.

    How:
    1. with the pipeline off or halted, nothing runs and no feature stays marked running;
    2. a run that continues a feature takes it only if it is still the running one; a run that
       starts the next feature does nothing while another is running;
    3. tell on_taken as soon as the slot is taken, so the clean-up knows what to free;
    4. work out the next move; a stop is reported and the slot freed for the next feature.
    """
    github = context.github
    running = github.labeled_issues(RUNNING_LABEL)
    if not enabled or github.labeled_issues(HALTED_LABEL):
        for issue in running:
            _interrupt(context, issue.number)
        return _nothing("The pipeline is off or halted; nothing runs.")
    issue = _pick(context, running, feature)
    if issue is None:
        # The feature to continue was closed or released: do not leave the others waiting.
        if feature and not running and queue(context):
            dispatch(0, 0)
        return _nothing("Nothing to run.")
    github.add_labels(issue.number, [RUNNING_LABEL])
    github.remove_label(issue.number, QUEUED_LABEL)
    on_taken(issue.number)
    try:
        plan = plan_feature(context, issue, fresh=feature == 0)
    except (GitHubError, LedgerError) as error:
        message = f"The pipeline could not read this feature: {error}\n\n{RESTART}"
        _stop(context, issue.number, None, Move(None, message), dispatch)
        raise
    if plan.dropped:
        github.create_comment(
            issue.number, "Its PR is closed, so the pipeline has dropped this feature."
        )
        _release(context, issue.number, dispatch)
        return _nothing(f"Feature {issue.number}: its PR is closed; dropped.")
    pr = plan.pr.number if plan.pr else None
    move = plan.move
    if move.step and hops >= MAX_HOPS:
        move = Move(None, f"Stopped after {MAX_HOPS} runs in a row. {RESTART}")
    if not move.step:
        _stop(context, issue.number, pr, move, dispatch)
        return _nothing(f"Feature {issue.number}: {move.message}")
    ref = plan.pr.head_ref if plan.pr else ""
    taken = Claim(feature=issue.number, pr=pr, step=move.step, ref=ref, hops=hops)
    taken.outcome.say(f"Feature {issue.number}: running {move.step}.")
    return taken


def _nothing(reason: str) -> Claim:
    """A run with nothing to do, with the reason for the log."""
    empty = Claim()
    empty.outcome.say(reason)
    return empty


def _interrupt(context: PrContext[PipelineGitHub], number: int) -> None:
    """Free a running feature because the pipeline is off or halted, and say so on its issue."""
    github = context.github
    github.create_comment(number, f"The pipeline is off or halted, so this stopped. {RESTART}")
    github.add_labels(number, [NEEDS_HUMAN_LABEL])
    github.remove_label(number, RUNNING_LABEL)
    _hand_back(context, number)


def _hand_back(context: PrContext[PipelineGitHub], number: int) -> None:
    """Take the pipeline's label off the feature's PRs, so the automatic review covers them
    again."""
    for pr in context.github.pulls_closing(number):
        if pr.head_repo == pr.base_repo:
            context.github.remove_label(pr.number, PIPELINE_LABEL)


def _pick(context: PrContext[PipelineGitHub], running: list[Issue], feature: int) -> Issue | None:
    """The issue to work on: the named running feature, else the next one waiting if none runs."""
    if feature:
        return next((issue for issue in running if issue.number == feature), None)
    if running:
        return None
    return next(iter(queue(context)), None)


def run_claimed(
    context: PrContext[PipelineGitHub], run: ClaudeRun[Claude], taken: Claim, *, dispatch: Dispatch
) -> Outcome:
    """Run the claimed step, then dispatch the next run or stop.

    How:
    1. a refused token or reached limit halts the whole pipeline and starts nothing;
    2. any other failure stops this feature and lets the next one start;
    3. after a clean step, stop if the team asked for the owner, else plan again.
    """
    github, number = context.github, taken.feature
    target = taken.pr or number
    outcome = run_step(taken.step, target, context, run)
    if outcome.code and _refused_work(run):
        github.add_labels(number, [HALTED_LABEL])
        github.remove_label(number, RUNNING_LABEL)
        _hand_back(context, number)
        github.create_comment(
            target,
            f"The pipeline is halted: Claude refused the {taken.step} step (the subscription "
            f"token or limit). Nothing else starts until you fix it and restart. {RESTART}",
        )
        return outcome
    if outcome.code:
        why = "\n".join(line.text for line in outcome.lines if line.error)
        message = f"The {taken.step} step stopped. {why}\n\n{RESTART}".replace("\n\n\n", "\n\n")
        _stop(context, number, taken.pr, Move(None, message), dispatch)
        return outcome
    _carry_on(context, taken, dispatch)
    return outcome


def _refused_work(run: ClaudeRun[Claude]) -> bool:
    """Whether the run failed because Claude will take no more work."""
    last: ClaudeOutput | None = getattr(run.claude, "last", None)
    if last is None:
        return False
    # Only what Claude said about the run, never the transcript, which quotes files and comments.
    result = result_message(last.stdout) or {}
    # A run Claude finished cleanly was not refused, whatever its words.
    if result and outcome_of(result) == "ok":
        return False
    return bool(NO_MORE_WORK.search(last.stderr + str(result.get("result", ""))))


def _carry_on(context: PrContext[PipelineGitHub], taken: Claim, dispatch: Dispatch) -> None:
    """After a clean step, dispatch the next run or stop at the next gate."""
    github, number = context.github, taken.feature
    issue = github.issue(number)
    if issue.state != "open":
        _release(context, number, dispatch)
        return
    plan = plan_feature(context, issue, fresh=False)
    pr = plan.pr.number if plan.pr else None
    labels = set(issue.labels) | set(plan.pr.labels if plan.pr else ())
    if plan.dropped:
        _release(context, number, dispatch)
    elif labels & {NEEDS_HUMAN_LABEL, STUCK_LABEL}:
        message = f"The team asks for you: read the latest comment. {RESTART}"
        _stop(context, number, pr, Move(None, message), dispatch)
    elif plan.move.step:
        dispatch(number, taken.hops + 1)
    else:
        _stop(context, number, pr, plan.move, dispatch)


def _stop(
    context: PrContext[PipelineGitHub],
    number: int,
    pr: int | None,
    move: Move,
    dispatch: Dispatch,
) -> None:
    """Stop a feature: one comment saying what the owner needs to do, then free the slot.

    A finished PR is left as it is; any other stop marks the issue as needing the owner.
    """
    github = context.github
    github.create_comment(pr or number, move.message)
    if not move.ready:
        github.add_labels(number, [NEEDS_HUMAN_LABEL])
        _hand_back(context, number)
    _release(context, number, dispatch)


def _release(context: PrContext[PipelineGitHub], number: int, dispatch: Dispatch) -> None:
    """Free the running slot and start the next waiting feature, if there is one."""
    context.github.remove_label(number, RUNNING_LABEL)
    context.github.remove_label(number, QUEUED_LABEL)
    if queue(context):
        dispatch(0, 0)


def abort(context: PrContext[PipelineGitHub], feature: int, *, dispatch: Dispatch) -> None:
    """Release a feature whose run died part way, so the queue does not wait for it for ever."""
    if any(i.number == feature for i in context.github.labeled_issues(RUNNING_LABEL)):
        message = f"The pipeline's run stopped before it finished; see the Actions log. {RESTART}"
        _stop(context, feature, None, Move(None, message), dispatch)
