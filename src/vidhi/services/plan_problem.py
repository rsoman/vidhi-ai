"""The engineer's report that the approved plan is wrong, found while writing the tests."""

from urllib.parse import quote, unquote

from vidhi.core.commands import REVISE_PLAN, RUN_NEXT
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub, TeamGitHub
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.team_github import text_refusal
from vidhi.core.team_message import your_turn
from vidhi.services.team_post import post_team


def report(github: TeamGitHub, project: str, pr: int, reason: str) -> Outcome:
    """Post what is wrong with the plan, which leaves the tests step unfinished."""
    words = " ".join(reason.split())
    outcome = Outcome()
    if not words:
        outcome.code = 1
        outcome.warn("Say on standard input what is wrong with the plan.")
        return outcome
    # The reason is the team's own text, so it may not hold a record or an approver's command.
    refusal = text_refusal(words)
    if refusal:
        outcome.code = 1
        outcome.warn(refusal)
        return outcome
    marker = f"<!-- harness-plan-problem v1 project={project} reason={quote(words, safe='')} -->"
    post_team(github, pr, your_turn(f"The approved plan is wrong: {words}\n{marker}"))
    outcome.say("The report is on the PR. Stop now; the owner decides.")
    return outcome


def reported_problem(context: PrContext[GitHub], pr: int, *, since: int) -> Outcome | None:
    """Why the tests step did not finish, when the engineer reported the plan wrong after the
    comment with the id `since`."""
    project = context.project.id
    for comment in context.github.comments(pr):
        if comment.id <= since or comment.author not in context.trusted:
            continue
        for marker in read_markers(comment.body, kind="plan-problem", project=project):
            reason = unquote(str(marker.fields["reason"])).rstrip(".")
            outcome = Outcome(code=1)
            outcome.warn(
                f"The tests step did not finish: the plan is wrong: {reason}. Comment "
                f"`{REVISE_PLAN.word}` to change the plan, or `{RUN_NEXT.word}` to go on with "
                "the approved one."
            )
            return outcome
    return None
