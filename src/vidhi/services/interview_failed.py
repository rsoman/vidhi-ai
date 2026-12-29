"""What is said after an interview job on GitHub failed or was cancelled."""

from urllib.parse import quote

from vidhi.config.env import environment
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, DraftGitHub
from vidhi.core.interview import NOTE_KIND, interview_is_on, is_create
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.run_record import Usage, format_record, read_run_records
from vidhi.services.interview import READY
from vidhi.services.interview_create import not_finished, note
from vidhi.services.sign_in import run_sign_in
from vidhi.services.ticket_totals import post_run_record


# Exempt from the argument limit: each is one fact of the failed job.
def report_failed(  # noqa: PLR0913
    context: PrContext[DraftGitHub],
    issue: int,
    *,
    comment_id: int | None,
    run_url: str,
    label: str = "",
    ran: str = "failure",
) -> Outcome:
    """Say that a create command did not finish, or record that a run died with unknown usage."""
    github = context.github
    outcome = Outcome()
    comment = github.comment(comment_id) if comment_id else None
    if comment is not None and comment.author not in context.approvers:
        return outcome
    if not interview_is_on(
        github.issue(issue),
        label_events=github.label_events(issue),
        approvers=context.approvers,
    ):
        return outcome
    comments = github.comments(issue)
    if comment is not None and is_create(comment):
        _say_once(context, issue, comments, comment.id)
    elif label != READY and ran != "skipped":
        # Without a create, only a run that reached Claude can have cost anything.
        _record_once(context, issue, comments, run_url=run_url, log=outcome)
    return outcome


def _say_once(
    context: PrContext[DraftGitHub], issue: int, comments: list[Comment], command: int
) -> None:
    """Say that this create command did not finish, unless that was said already."""
    said = any(
        marker.fields.get("comment") == str(command)
        for comment in comments
        if comment.author in context.trusted
        for marker in read_markers(comment.body, kind=NOTE_KIND, project=context.project.id)
    )
    if not said:
        note(context, issue, not_finished("the run stopped before it was done"), command)


def _record_once(
    context: PrContext[DraftGitHub],
    issue: int,
    comments: list[Comment],
    *,
    run_url: str,
    log: Outcome,
) -> None:
    """Leave a run record with unknown usage, unless this run already left a record."""
    link = quote(run_url, safe="") or "none"
    records = read_run_records(comments, project=context.project.id, trusted=context.trusted)
    if any(record.fields.get("run") == link for record in records):
        return
    record = format_record(
        context.project,
        role="product-owner",
        step="issue",
        round_number=1 + sum(record.fields["step"] == "issue" for record in records),
        harness="none",
        head="",
        usage=Usage(None, 0, 0, 0, 0, 0, 0.0, counted=False),
        outcome="error",
        sign_in=run_sign_in(environment()).kind,
    )
    # The record says it ran on GitHub, and where, as every run there does.
    record = record.replace(" outcome=error", f" outcome=error ran_on=github run={link}")
    post_run_record(context, issue, record, log)
