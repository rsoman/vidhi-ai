"""Status updates for features other than the one a run is working on."""

from vidhi.core.constants import NEEDS_HUMAN_LABEL, RUNNING_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, Issue, PipelineGitHub
from vidhi.core.next_step import Stop, for_pipeline
from vidhi.core.outcome import Outcome
from vidhi.core.status_comment import behind_text, running_text, stopped_text
from vidhi.services.issue_prs import hand_back
from vidhi.services.pipeline import queue
from vidhi.services.status_comment import comment_url, open_pr, show
from vidhi.services.team_post import post_team


def show_waiting(context: PrContext[PipelineGitHub], running: int, log: Outcome) -> None:
    """Tell each waiting feature which one it waits behind. It never stops the running step."""
    try:
        for other in queue(context):
            show(context, other.number, None, behind_text(running), log)
    except GitHubError as error:
        log.say(f"The waiting features could not be told: {error}")


def show_closed(context: PrContext[PipelineGitHub], number: int, log: Outcome) -> None:
    """A feature closed between two steps still has its running mark: take it off and stop
    showing it as running."""
    try:
        closed = context.github.labeled_issues(RUNNING_LABEL, "closed")
        if any(issue.number == number for issue in closed):
            context.github.remove_label(number, RUNNING_LABEL)
            show(context, number, None, stopped_text(), log)
    except GitHubError as error:
        log.say(f"The closed feature could not be read: {error}")


def tell_waiting(
    context: PrContext[PipelineGitHub], number: int, message: str, log: Outcome
) -> None:
    """Say on the next waiting feature why nothing started it."""
    place = open_pr(context, number) or number
    comment = post_team(context.github, place, message)
    show(context, number, None, stopped_text(comment_url(context, place, comment)), log)


# Exempt from the argument limit: it needs the feature, its PR, the step, its run and the log.
def show_running(  # noqa: PLR0913, PLR0917
    context: PrContext[PipelineGitHub],
    number: int,
    pr: int | None,
    step: str,
    run_url: str,
    log: Outcome,
) -> None:
    """Show the step that runs now, and tell the features that wait which one they wait behind."""
    show(context, number, pr, running_text(step, run_url), log, running=step)
    show_waiting(context, number, log)


def interrupt(context: PrContext[PipelineGitHub], number: int, log: Outcome) -> None:
    """Free a running feature because the pipeline is off or halted, and say so on its issue."""
    github = context.github
    switch = "Set the variable `VIDHI_PIPELINE` to `on` in the repository's settings, if it is off."
    stop = Stop((switch,), "The pipeline was switched off or halted while this was running.")
    place = open_pr(context, number) or number
    comment = post_team(context.github, place, for_pipeline(stop))
    show(context, number, None, stopped_text(comment_url(context, place, comment)), log)
    github.add_labels(number, [NEEDS_HUMAN_LABEL])
    github.remove_label(number, RUNNING_LABEL)
    hand_back_quietly(context, number)


def hand_back_quietly(context: PrContext[PipelineGitHub], number: int) -> None:
    """Hand the feature's PRs back to the automatic review, as far as GitHub allows."""
    try:
        hand_back(context, number)
    except GitHubError:
        # The feature must still be freed, or the queue waits for it for ever.
        return


def pick(context: PrContext[PipelineGitHub], running: list[Issue], feature: int) -> Issue | None:
    """The issue to work on: the named running feature, else the next one waiting if none runs."""
    if feature:
        return next((issue for issue in running if issue.number == feature), None)
    if running:
        return None
    return next(iter(queue(context)), None)
