"""Status updates for features other than the one a run is working on."""

from vidhi.core.constants import RUNNING_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, PipelineGitHub
from vidhi.core.outcome import Outcome
from vidhi.core.status_comment import behind_text, stopped_text
from vidhi.services.pipeline import queue
from vidhi.services.status_comment import comment_url, open_pr, show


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
    comment = context.github.create_comment(place, message)
    show(context, number, None, stopped_text(comment_url(context, place, comment)), log)
