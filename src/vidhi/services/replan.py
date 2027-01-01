"""Reads where a revised plan stands, and holds a ready pull request while it is revised."""

from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub, GitHubError
from vidhi.core.replan import Replan, replan, tests_to_redo
from vidhi.core.team_message import working
from vidhi.services.plan import current_standing, plan_review_needed, waiting_revisions
from vidhi.services.plan_refusal import PLANS_FOLDER
from vidhi.services.team_post import post_team


def replan_of(context: PrContext[GitHub], pr: int, comments: list[Comment]) -> Replan:
    """Where revising the plan after the tests stands on this pull request."""
    standing = current_standing(context, pr=pr, comments=comments)
    return replan(
        comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
        approval=standing.approval if standing.approved else None,
        plan_review=plan_review_needed(context.github, pr),
        waiting=bool(waiting_revisions(context, comments).waiting),
    )


def listed_tests(github: GitHub, pr: int) -> frozenset[str]:
    """The tests to redo that the pull request's plan lists."""
    head = github.pull_request(pr).head_sha
    plans = [path for path in github.changed_files(pr) if path.startswith(PLANS_FOLDER)]
    return frozenset[str]().union(
        *(tests_to_redo(github.file_text(path, head) or "") for path in plans)
    )


def hold_ready_pr(context: PrContext[GitHub], pr: int, comments: list[Comment]) -> None:
    """Turn a ready pull request back to draft while its plan is revised, so it is not merged
    half done."""
    if not replan_of(context, pr, comments).replanning or context.github.pull_request(pr).draft:
        return
    try:
        context.github.convert_to_draft(pr)
    except GitHubError as error:
        note = f"The pull request could not be turned back to draft: {error}. Do not merge it yet."
        post_team(context.github, pr, working(note))
