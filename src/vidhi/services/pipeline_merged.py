"""Shows a ticket as done when its PR is merged."""

from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, MergeReader
from vidhi.core.outcome import Outcome
from vidhi.services.status_comment import show_done


def mark_merged(context: PrContext[MergeReader], sha: str) -> Outcome:
    """Show as done the status of each PR merged by this commit and of each issue it closes. A
    place with no status comment is left alone, so a PR the team never worked on gets none."""
    outcome = Outcome()
    try:
        merged = context.github.merged_pulls(sha)
    except GitHubError as error:
        outcome.say(f"The merged PRs of {sha} could not be read: {error}")
        return outcome
    for pr in merged:
        issues = context.github.issues_closed(pr) or (pr,)
        for number in issues:
            show_done(context, number, pr, outcome)
        outcome.say(f"PR {pr} is merged; its status shows done.")
    return outcome
