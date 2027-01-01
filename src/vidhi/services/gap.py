"""The engineer's report of a gap in the plan, which ends the run without finishing it."""

from vidhi.core.context import PrContext
from vidhi.core.gap import BUILD_STEPS, gap_comment, gap_standing, gap_stop, read_gap
from vidhi.core.github import GitHub, TeamGitHub
from vidhi.core.markers import read_markers
from vidhi.core.next_step import Stop
from vidhi.core.outcome import Outcome
from vidhi.core.questions import QuestionError
from vidhi.core.team_github import text_refusal
from vidhi.services.plan_problem import reported_problem
from vidhi.services.team_post import post_team


def report(github: TeamGitHub, project: str, pr: int, text: str) -> Outcome:
    """Post the question about a gap, once it says everything and holds no command."""
    # The report is the team's own text, so it may not hold a record or an approver's command.
    refusal = text_refusal(" ".join(text.split()))
    if refusal:
        return _refused(refusal)
    try:
        gap = read_gap(text)
    except QuestionError as error:
        return _refused(str(error))
    outcome = Outcome()
    post_team(github, pr, gap_comment(gap, project=project, pr=pr))
    outcome.say("The question is on the PR. Stop now; the owner decides.")
    return outcome


def _refused(why: str) -> Outcome:
    """A report that is not posted, with the reason."""
    outcome = Outcome(code=1)
    outcome.warn(why)
    return outcome


def reported_gap(context: PrContext[GitHub], pr: int, *, since: int) -> Outcome | None:
    """Why the step did not finish, when a gap was reported after the comment with this id."""
    for comment in context.github.comments(pr):
        if comment.id <= since or comment.author not in context.trusted:
            continue
        if read_markers(comment.body, kind="gap", project=context.project.id):
            outcome = Outcome(code=1)
            outcome.warn("The step did not finish: there is a gap in the plan. See the question.")
            return outcome
    return None


def stopped_to_ask(context: PrContext[GitHub], pr: int, *, step: str, since: int) -> Outcome | None:
    """Why the step is not finished, when the engineer stopped to ask the owner."""
    if step == "tests":
        return reported_problem(context, pr, since=since)
    return reported_gap(context, pr, since=since) if step in BUILD_STEPS else None


def gap_asked(context: PrContext[GitHub], pr: int) -> Stop | None:
    """The stop for a gap a step just asked about, so the owner is asked only once."""
    standing = gap_standing(
        context.github.comments(pr),
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )
    return gap_stop(standing.costly) if standing.waiting else None
