"""Keeps the totals line of a ticket up to date each time a run record is posted."""

from vidhi.adapters.app_token import AppTokenError
from vidhi.config.wiring import MissingTokenError, app_context
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub, GitHubError
from vidhi.core.outcome import Outcome
from vidhi.core.review_counts import NOT_KNOWN, count, findings_of, sentence
from vidhi.core.run_record import read_run_records
from vidhi.core.ticket_totals import add_up, totals_line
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
        comments = [context.github.comments(place) for place in places]
    except GitHubError as error:
        _not_updated(log, error)
        return
    line = _line(context, comments)
    for place in places:
        set_totals(context, place, line, log)


def _line(context: PrContext[GitHub], places: list[list[Comment]]) -> str:
    """The totals line of a ticket, with its blocking findings once a review ran."""
    project, trusted = context.project.id, context.trusted
    records = [
        record
        for comments in places
        for record in read_run_records(comments, project=project, trusted=trusted)
    ]
    line = totals_line(add_up(records))
    lists = [
        findings_of([c for c in comments if c.author in trusted], project=project)
        for comments in places
    ]
    readable = [found for found in lists if found is not None]
    if len(readable) != len(lists):
        return f"{line}. {NOT_KNOWN}"
    found = sentence(count(tuple(f for one in readable for f in one), records))
    return f"{line}. {found}" if found else line


def _writer(context: PrContext[GitHub], number: int, posted: int) -> PrContext[GitHub]:
    """The context that writes as the agent App: the given one when it posted the record as a
    trusted account that is not a person who approves."""
    comments = context.github.comments(number)
    author = next((comment.author for comment in comments if comment.id == posted), "")
    if author in context.trusted and author not in context.approvers:
        return context
    return app_context(context)


def _places(github: GitHub, number: int) -> list[int]:
    """The ticket of this issue or PR: the issue it belongs to, or itself, then every PR that
    belongs to that issue."""
    root = github.issue_closed_by(number) or number
    pulls = [
        pr.number
        for pr in github.pulls_closing(root)
        if pr.number != root and github.issue_closed_by(pr.number) == root
    ]
    return [root, *pulls]


def _not_updated(log: Outcome, error: Exception) -> None:
    """Say in the run's log why the totals stay as they were."""
    log.say(NOT_UPDATED.format(why=str(error).rstrip(".")))
