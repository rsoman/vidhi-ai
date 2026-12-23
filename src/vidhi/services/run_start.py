"""Names a run before it starts, and starts it."""

from collections.abc import Callable

from vidhi.core.commands import RUN_NEXT
from vidhi.core.constants import (
    HALTED_LABEL,
    NEEDS_HUMAN_LABEL,
    PIPELINE_LABEL,
    RUNNING_LABEL,
)
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, Issue, PipelineGitHub
from vidhi.core.ledger import LedgerError
from vidhi.core.outcome import Outcome
from vidhi.core.run_record import read_run_records
from vidhi.core.status_comment import run_title_text, stopped_text
from vidhi.services.pipeline import queue
from vidhi.services.pipeline_plan import look_ahead
from vidhi.services.status_comment import comment_url, open_pr, show

# Starts a run of the project's pipeline file with these inputs.
Send = Callable[[dict[str, str]], None]
# What GitHub says when the pipeline file is older and does not know an input.
UNKNOWN_INPUT = "Unexpected inputs"


def title_for(context: PrContext[PipelineGitHub], number: int, pr: int | None, step: str) -> str:
    """The name of the run that does this step for the feature now."""
    records = read_run_records(
        context.github.comments(pr or number), project=context.project.id, trusted=context.trusted
    )
    done = sum(1 for record in records if record.fields["step"] == step)
    return run_title_text(number, step, done + 1)


def next_title(context: PrContext[PipelineGitHub], feature: int) -> str:
    """The name of the next run for the feature (0 for the next one waiting), or "" when it would
    do no step or GitHub cannot be read. It changes nothing on GitHub."""
    try:
        if not feature and _nothing_can_start(context):
            return ""
        issue = _issue(context, feature)
        if issue is None:
            return ""
        plan = look_ahead(context, issue, fresh=feature == 0)
        if not plan.move.step:
            return ""
        pr = plan.pr.number if plan.pr else None
        return title_for(context, issue.number, pr, plan.move.step)
    except (GitHubError, LedgerError):
        return ""


def _nothing_can_start(context: PrContext[PipelineGitHub]) -> bool:
    """Whether a waiting feature would not start now: one is running, or all are halted."""
    github = context.github
    return bool(github.labeled_issues(RUNNING_LABEL) or github.labeled_issues(HALTED_LABEL))


def _issue(context: PrContext[PipelineGitHub], feature: int) -> Issue | None:
    """The named feature, else the next one waiting."""
    if feature:
        return context.github.issue(feature)
    return next(iter(queue(context)), None)


def start_run(context: PrContext[PipelineGitHub], feature: int, hops: int, send: Send) -> Outcome:
    """Start the next run with its name, and tell the owner when GitHub refuses."""
    title = next_title(context, feature)
    outcome = Outcome()
    try:
        send_run(send, feature, hops, title)
    except GitHubError as error:
        _refused(context, feature, error, outcome)
    return outcome


def send_run(send: Send, feature: int, hops: int, title: str) -> None:
    """Start the run, trying again without the name when the pipeline file does not take one."""
    inputs = {"feature": str(feature), "hops": str(hops)}
    if not title:
        send(inputs)
        return
    try:
        send({**inputs, "title": title})
    except GitHubError as error:
        # GitHub answers 422 to an input the file does not declare.
        if error.status != 422:
            raise
        send(inputs)


def _refused(
    context: PrContext[PipelineGitHub], feature: int, error: GitHubError, log: Outcome
) -> None:
    """Say on the feature that its run did not start, and free it so /run-next can try again."""
    message = (
        f"The pipeline could not start the next run: {error}. Comment `{RUN_NEXT.word}` to try "
        "again."
    )
    log.warn(message)
    try:
        issue = _issue(context, feature)
        if issue is None:
            return
        if RUNNING_LABEL in issue.labels:
            _free(context, issue.number)
        place = open_pr(context, issue.number) or issue.number
        comment = context.github.create_comment(place, message)
        url = comment_url(context, place, comment)
        show(context, issue.number, None, stopped_text(url), log)
    except GitHubError as failed:
        log.warn(f"The owner could not be told: {failed}")


def _free(context: PrContext[PipelineGitHub], number: int) -> None:
    """Take a running feature out of the pipeline's hands until the owner asks again."""
    context.github.add_labels(number, [NEEDS_HUMAN_LABEL])
    context.github.remove_label(number, RUNNING_LABEL)
    for pr in context.github.pulls_closing(number):
        if pr.head_repo == pr.base_repo:
            context.github.remove_label(pr.number, PIPELINE_LABEL)
