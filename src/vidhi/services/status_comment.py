"""The one comment on an issue and its PR that always shows the present state."""

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub, GitHubError, PipelineGitHub
from vidhi.core.ledger import LedgerError
from vidhi.core.outcome import Outcome
from vidhi.core.phases import done_lines
from vidhi.core.pipeline_state import PrState
from vidhi.core.status_comment import (
    HEADING,
    done_text,
    is_status,
    status_body,
    status_parts,
)
from vidhi.core.team_message import working
from vidhi.services.issue_prs import issue_prs
from vidhi.services.pipeline_plan import read_state
from vidhi.services.status_phases import phase_text

FAILED = "The status comment could not be written: {why}"


def open_pr(context: PrContext[PipelineGitHub], number: int) -> int | None:
    """The feature's open PR, or None when there is none or GitHub cannot be read."""
    try:
        pr = issue_prs(context.github, number).open_own
    except GitHubError:
        return None
    return pr.number if pr else None


def comment_url(context: PrContext[PipelineGitHub], number: int, comment_id: int) -> str:
    """The web address of one comment on an issue or PR."""
    repository = context.project.repository
    return f"https://github.com/{repository}/issues/{number}#issuecomment-{comment_id}"


def show(  # noqa: PLR0913
    context: PrContext[PipelineGitHub],
    number: int,
    pr: int | None,
    text: str,
    log: Outcome,
    *,
    running: str = "",
    waiting: bool = False,
) -> None:
    """Put the same status, with the phase lines, on the issue and on its PR. running is the step
    that runs now and waiting is whether the team waits for the owner. A refusal is noted and
    never raised."""
    pr = pr or open_pr(context, number)
    try:
        phases = phase_text(context, number, pr, running=running, waiting=waiting)
    except GitHubError as error:
        log.say(FAILED.format(why=error))
        return
    for place in (number, pr):
        if place is None:
            continue
        try:
            _write(context, place, text=f"{text}\n\n{phases}", create=True)
        except GitHubError as error:
            log.say(FAILED.format(why=error))


def show_done(
    context: PrContext[PipelineGitHub], number: int, pr: int | None, log: Outcome
) -> None:
    """Show a merged ticket as done, with every phase finished. Its totals line stays."""
    try:
        issue = context.github.issue(number)
        request = context.github.pull_request(pr) if pr else None
        state = read_state(context, issue, request) if request else None
        bug = "bug" in (*issue.labels, *(request.labels if request else ()))
        lines = done_lines(state or PrState(spec_approved=True, head="", bug=bug))
    except (GitHubError, LedgerError) as error:
        log.say(FAILED.format(why=error))
        return
    text = f"{done_text()}\n\n" + "\n".join(f"- {line}" for line in lines)
    for place in (number, pr):
        if place is None:
            continue
        try:
            _write(context, place, text=text, create=False)
        except GitHubError as error:
            log.say(FAILED.format(why=error))


def set_totals(context: PrContext[GitHub], place: int, line: str, log: Outcome) -> None:
    """Put the totals line on a place's status comment. A refusal is noted and never raised."""
    try:
        _write(context, place, totals=line, create=True)
    except GitHubError as error:
        log.say(FAILED.format(why=error))


def _write(
    context: PrContext[GitHub],
    place: int,
    *,
    text: str = "",
    totals: str = "",
    create: bool,
) -> None:
    """Change the harness's status comment there, or post the first one unless create is false.
    What is not given stays as it was."""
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
    if create:
        context.github.create_comment(place, status_body(text or working(HEADING), totals, project))
