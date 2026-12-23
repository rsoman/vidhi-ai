"""Names a run before it starts, and starts it."""

from collections.abc import Callable

from vidhi.core.commands import RUN_NEXT
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, Issue, PipelineGitHub
from vidhi.core.ledger import LedgerError
from vidhi.core.outcome import Outcome
from vidhi.core.run_record import read_run_records
from vidhi.core.status_comment import run_title_text, stopped_text
from vidhi.services.pipeline import queue
from vidhi.services.pipeline_plan import plan_feature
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
    """The name of the next run for the feature (0 for the next one waiting), or "" when it has
    no step or GitHub cannot be read."""
    try:
        issue = _issue(context, feature)
        if issue is None:
            return ""
        plan = plan_feature(context, issue, fresh=feature == 0)
        if not plan.move.step:
            return ""
        pr = plan.pr.number if plan.pr else None
        return title_for(context, issue.number, pr, plan.move.step)
    except (GitHubError, LedgerError):
        return ""


def _issue(context: PrContext[PipelineGitHub], feature: int) -> Issue | None:
    """The named feature, else the next one waiting."""
    if feature:
        return context.github.issue(feature)
    return next(iter(queue(context)), None)


def start_run(context: PrContext[PipelineGitHub], feature: int, hops: int, send: Send) -> Outcome:
    """Start the next run with its name, without it for an older pipeline file, and tell the
    owner when GitHub refuses."""
    title = next_title(context, feature)
    inputs = {"feature": str(feature), "hops": str(hops)}
    outcome = Outcome()
    try:
        _send(send, inputs, title)
    except GitHubError as error:
        _refused(context, feature, error, outcome)
    return outcome


def _send(send: Send, inputs: dict[str, str], title: str) -> None:
    """Start the run, trying again without the name when the file does not take one."""
    if not title:
        send(inputs)
        return
    try:
        send({**inputs, "title": title})
    except GitHubError as error:
        if UNKNOWN_INPUT not in str(error):
            raise
        send(inputs)


def _refused(
    context: PrContext[PipelineGitHub], feature: int, error: GitHubError, log: Outcome
) -> None:
    """Say on the feature that its run did not start."""
    issue = _issue(context, feature)
    if issue is None:
        log.warn(f"The pipeline could not start the next run: {error}")
        return
    place = open_pr(context, issue.number) or issue.number
    message = (
        f"The pipeline could not start the next run: {error}. Comment `{RUN_NEXT.word}` to try "
        "again."
    )
    comment = context.github.create_comment(place, message)
    show(context, issue.number, None, stopped_text(comment_url(context, place, comment)), log)
    log.warn(message)
