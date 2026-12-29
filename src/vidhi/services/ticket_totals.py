"""Keeps the totals line of a ticket up to date each time a run record is posted."""

from vidhi.adapters.app_token import AppTokenError
from vidhi.config.wiring import MissingTokenError, app_context
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub, GitHubError
from vidhi.core.outcome import Outcome
from vidhi.core.run_record import read_run_records
from vidhi.core.ticket_totals import ClosingLines, add_up, totals_line
from vidhi.services.status_comment import set_totals

NOT_UPDATED = (
    "The totals were not updated: {why}. Nothing to do now: the next run that ends on this "
    "ticket counts every run again."
)


def post_run_record(context: PrContext[GitHub], number: int, record: str, log: Outcome) -> None:
    """Post a run record on an issue or PR, then update the ticket's totals line. Only a failure
    to post the record is raised."""
    posted = context.github.create_comment(number, record)
    try:
        writer = _writer(context, number, posted)
    except (GitHubError, AppTokenError, MissingTokenError) as error:
        _not_updated(log, error)
        return
    update_totals(writer, number, log)


def update_totals(context: PrContext[GitHub], number: int, log: Outcome) -> None:
    """Read every run record of the ticket and write its totals line in each place."""
    try:
        places = _places(context.github, number)
        records = [
            record
            for place in places
            for record in read_run_records(
                context.github.comments(place),
                project=context.project.id,
                trusted=context.trusted,
            )
        ]
    except GitHubError as error:
        _not_updated(log, error)
        return
    line = totals_line(add_up(records))
    for place in places:
        set_totals(context, place, line, log)


def _writer(context: PrContext[GitHub], number: int, posted: int) -> PrContext[GitHub]:
    """The context that writes as the agent App: the given one when it posted the record as a
    trusted account that is not a person who approves."""
    comments = context.github.comments(number)
    author = next((comment.author for comment in comments if comment.id == posted), "")
    if author in context.trusted and author not in context.approvers:
        return context
    return app_context(context)


def _places(github: GitHub, number: int) -> list[int]:
    """The ticket of this issue or PR: its lowest closed issue, or itself, then every PR whose
    lowest closed issue that is."""
    found = github.closing_lines(number)
    root = (_lowest_issue(github, found) if found else None) or number
    pulls = [
        closer.number
        for closer in github.closers(root)
        if closer.number != root and _lowest_issue(github, closer) == root
    ]
    return [root, *pulls]


def _lowest_issue(github: GitHub, place: ClosingLines) -> int | None:
    """The lowest number the place closes that is an issue GitHub has, or None."""
    for number in sorted(place.closes):
        closed = github.closing_lines(number)
        if closed and not closed.is_pr:
            return number
    return None


def _not_updated(log: Outcome, error: Exception) -> None:
    """Say in the run's log why the totals stay as they were."""
    log.warn(NOT_UPDATED.format(why=str(error).rstrip(".")))
