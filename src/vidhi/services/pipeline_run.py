"""One pipeline run: take a feature, run its next step, then carry on or stop. Only one runs at a
time.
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
)
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, Issue, PipelineGitHub
from vidhi.core.ledger import LedgerError
from vidhi.core.next_step import Stop, for_pipeline, team_asks, unreadable
from vidhi.core.outcome import Outcome
from vidhi.core.pipeline import Move
from vidhi.core.run_record import outcome_of
from vidhi.services.pipeline import queue
from vidhi.services.pipeline_plan import plan_feature
from vidhi.services.questions import example_answer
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
    """What a run took on. feature is 0 when there is nothing to run."""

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
    """Take the feature to work on and its step, or release what cannot continue."""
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
        broken = isinstance(error, LedgerError)
        why = f"GitHub did not answer: {error}"
        stop = unreadable(error) if broken else Stop((), why)
        _stop(context, issue.number, None, Move(None, stop), dispatch)
        raise
    if plan.dropped:
        github.create_comment(issue.number, plan.move.message)
        _release(context, issue.number, dispatch)
        return _nothing(f"Feature {issue.number}: its PR is closed; dropped.")
    pr = plan.pr.number if plan.pr else None
    move = plan.move
    if move.step and hops >= MAX_HOPS:
        move = Move(None, Stop((), f"The pipeline stops after {MAX_HOPS} runs in a row."))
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
    switch = "Set the variable `VIDHI_PIPELINE` to `on` in the repository's settings, if it is off."
    stop = Stop((switch,), "The pipeline was switched off or halted while this was running.")
    github.create_comment(_open_pr(context, number) or number, for_pipeline(stop))
    github.add_labels(number, [NEEDS_HUMAN_LABEL])
    github.remove_label(number, RUNNING_LABEL)
    _hand_back(context, number)


def _hand_back(context: PrContext[PipelineGitHub], number: int) -> None:
    """Take the pipeline's label off the feature's PRs, so the automatic review covers them
    again."""
    try:
        for pr in context.github.pulls_closing(number):
            if pr.head_repo == pr.base_repo:
                context.github.remove_label(pr.number, PIPELINE_LABEL)
    except GitHubError:
        # The feature must still be freed, or the queue waits for it for ever.
        return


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
    """Run the step, then start the next run or stop."""
    github, number = context.github, taken.feature
    target = taken.pr or number
    outcome = run_step(taken.step, target, context, run)
    if outcome.code and _refused_work(run):
        github.add_labels(number, [HALTED_LABEL])
        github.remove_label(number, RUNNING_LABEL)
        _hand_back(context, number)
        action = (
            "Wait until your Claude limit is back, or put a new token in the secret "
            "`CLAUDE_CODE_OAUTH_TOKEN` in the repository's settings."
        )
        why = f"Claude refused the {taken.step} step, so the pipeline is halted for every issue."
        github.create_comment(target, for_pipeline(Stop((action,), why)))
        return outcome
    if outcome.code:
        why = "\n".join(line.text for line in outcome.lines if line.error)
        labels = github.issue(number).labels
        if taken.pr:
            labels = (*labels, *github.pull_request(taken.pr).labels)
        asked = team_asks(labels, why, lambda: example_answer(context, taken.pr, number))
        stop = asked or Stop((), f"The {taken.step} step stopped. {why}")
        _stop(context, number, taken.pr, Move(None, stop), dispatch)
        return outcome
    _carry_on(context, taken, dispatch, outcome.last_message)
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


def _carry_on(
    context: PrContext[PipelineGitHub], taken: Claim, dispatch: Dispatch, last: str
) -> None:
    """After a clean step, dispatch the next run or stop at the next gate. last is the team's last
    message, shown when the step may have left no word for the owner."""
    github, number = context.github, taken.feature
    issue = github.issue(number)
    if issue.state != "open":
        _release(context, number, dispatch)
        return
    plan = plan_feature(context, issue, fresh=False)
    pr = plan.pr.number if plan.pr else None
    labels = (*issue.labels, *(plan.pr.labels if plan.pr else ()))
    asked = team_asks(labels, last, lambda: example_answer(context, pr, number))
    if plan.dropped:
        _release(context, number, dispatch)
    elif asked:
        _stop(context, number, pr, Move(None, asked), dispatch)
    elif plan.move.step:
        dispatch(number, taken.hops + 1)
    else:
        _stop(context, number, pr, plan.move.with_last(last), dispatch)


def _open_pr(context: PrContext[PipelineGitHub], number: int) -> int | None:
    """The feature's open PR, or None when there is none or GitHub cannot be read."""
    try:
        linked = context.github.pulls_closing(number)
    except GitHubError:
        return None
    own = (pr.number for pr in linked if pr.state == "open" and pr.head_repo == pr.base_repo)
    return next(own, None)


def _stop(
    context: PrContext[PipelineGitHub],
    number: int,
    pr: int | None,
    move: Move,
    dispatch: Dispatch,
) -> None:
    """Stop a feature, say what the owner needs to do and free the slot."""
    github = context.github
    github.create_comment(pr or _open_pr(context, number) or number, move.message)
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
        stop = Stop((), "The pipeline's run stopped before it finished; see the Actions log.")
        _stop(context, feature, None, Move(None, stop), dispatch)
