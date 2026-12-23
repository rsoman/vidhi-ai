"""The one comment on an issue and its PR that always shows the present state."""

from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHubError, PipelineGitHub
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.status_comment import marker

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
            _write(context, place, f"{text}\n{marker(context.project.id)}")
        except GitHubError as error:
            log.say(FAILED.format(why=error))


def _write(context: PrContext[PipelineGitHub], place: int, body: str) -> None:
    """Change the harness's status comment there, or post the first one."""
    for comment in context.github.comments(place):
        if _is_status(context, comment):
            if comment.body != body:
                context.github.update_comment(comment.id, body)
            return
    context.github.create_comment(place, body)


def _is_status(context: PrContext[PipelineGitHub], comment: Comment) -> bool:
    """Whether the harness wrote this status comment. An approver's comment that quotes it is
    not one."""
    own = comment.author in context.trusted and comment.author not in context.approvers
    ends = comment.body.rstrip().endswith(marker(context.project.id))
    return (
        own and ends and bool(read_markers(comment.body, kind="status", project=context.project.id))
    )
