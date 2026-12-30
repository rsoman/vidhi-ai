"""After a step on the owner's computer: says what the owner does next, when it is their turn."""

from vidhi.core.constants import AI_BUILT_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, Issue, PipelineGitHub, PullRequest
from vidhi.core.ledger import LedgerError
from vidhi.core.next_step import Stop, for_computer, team_asks, unreadable
from vidhi.core.outcome import Outcome
from vidhi.core.steps import ISSUE_STEPS, STARTING_STEPS
from vidhi.services.issue_prs import issue_prs
from vidhi.services.pipeline_plan import first_move, pr_move
from vidhi.services.questions import example_answer, question_text
from vidhi.services.team_post import post_team


def tell_owner(
    context: PrContext[PipelineGitHub], step: str, number: int, outcome: Outcome
) -> None:
    """Post and print what the owner does next. Says nothing while the next step can run, or
    after a walkthrough, which leaves the work where it was."""
    if step == "walkthrough":
        return
    try:
        issue, pr = _feature(context, step, number)
        if issue is None:
            return
        stop = _next_stop(context, step, (issue, pr), outcome)
        if stop is None:
            return
        target = pr.number if pr else issue.number
        message = for_computer(stop, target)
        post_team(context.github, target, message)
    except GitHubError as error:
        outcome.warn(f"Could not say on GitHub what comes next: {error}")
        return
    outcome.say(message)


def _feature(
    context: PrContext[PipelineGitHub], step: str, number: int
) -> tuple[Issue | None, PullRequest | None]:
    """The issue and its open PR. No issue when this is not the team's own work."""
    github = context.github
    if step in STARTING_STEPS:
        return github.issue(number), issue_prs(github, number).open_own
    if step in ISSUE_STEPS:
        return None, None
    pr = github.pull_request(number)
    issue = github.issue_closed_by(number)
    if AI_BUILT_LABEL not in pr.labels or pr.state != "open" or issue is None:
        return None, None
    return github.issue(issue), pr


def _next_stop(
    context: PrContext[PipelineGitHub],
    step: str,
    feature: tuple[Issue, PullRequest | None],
    outcome: Outcome,
) -> Stop | None:
    """Why the owner has to act now, or None when the next step can run."""
    issue, pr = feature
    if step in STARTING_STEPS and pr is None:
        shared = issue_prs(context.github, issue.number).stop()
        if shared:
            return shared
    failed = "\n".join(line.text for line in outcome.lines if line.error) if outcome.code else ""
    labels = (*issue.labels, *(pr.labels if pr else ()))
    places = (pr.number if pr else None, issue.number)
    stop = team_asks(
        labels,
        outcome.last_message,
        lambda: example_answer(context, *places),
        lambda: question_text(context, *places),
    )
    if stop is None:
        try:
            move = pr_move(context, issue, pr, fresh=False) if pr else first_move(context, issue)
            stop = move.with_last(outcome.last_message).stop
        except LedgerError as error:
            stop = unreadable(error)
    if outcome.code:
        return (stop or Stop((), f"The {step} step stopped.")).because(failed)
    return stop
