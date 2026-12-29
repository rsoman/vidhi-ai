"""The one comment on an issue and its PR that always shows the present state."""

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub, GitHubError, PipelineGitHub
from vidhi.core.outcome import Outcome
from vidhi.core.status_comment import HEADING, is_status, status_body, status_parts

FAILED = "The status comment could not be written: {why}"


def open_pr(context: PrContext[PipelineGitHub], number: int) -> int | None:
    """The feature's open PR, or None when there is none or GitHub cannot be read."""
    try:
        linked = context.github.pulls_closing(number)
    except GitHubError:
        return None
    own = (pr.number for pr in linked if pr.state == "open" and pr.head_repo == pr.base_repo)
    return next(own, None)


def comment_url(context: PrContext[PipelineGitHub], number: int, comment_id: int) -> str:
    """The web address of one comment on an issue or PR."""
    repository = context.project.repository
    return f"https://github.com/{repository}/issues/{number}#issuecomment-{comment_id}"


def show(
    context: PrContext[PipelineGitHub], number: int, pr: int | None, text: str, log: Outcome
) -> None:
    """Put the same status on the issue and on its PR. A refusal is noted and never raised."""
    pr = pr or open_pr(context, number)
    for place in (number, pr):
        if place is None:
            continue
        try:
            _write(context, place, text=text)
        except GitHubError as error:
            log.say(FAILED.format(why=error))


def set_totals(context: PrContext[GitHub], place: int, line: str, log: Outcome) -> None:
    """Put the totals line on a place's status comment. A refusal is noted and never raised."""
    try:
        _write(context, place, totals=line)
    except GitHubError as error:
        log.say(FAILED.format(why=error))


def _write(context: PrContext[GitHub], place: int, *, text: str = "", totals: str = "") -> None:
    """Change the harness's status comment there, or post the first one. What is not given stays
    as it was."""
    project = context.project.id
    for comment in context.github.comments(place):
        if is_status(
            comment, project=project, trusted=context.trusted, approvers=context.approvers
        ):
            old_text, old_totals = status_parts(comment.body, project)
            body = status_body(text or old_text, totals or old_totals, project)
            if comment.body != body:
                context.github.update_comment(comment.id, body)
            return
    context.github.create_comment(place, status_body(text or HEADING, totals, project))
