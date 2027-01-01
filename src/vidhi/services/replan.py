"""Reads where a revised plan stands, and holds a ready pull request while it is revised."""

from vidhi.core.constants import APPROVED_PLAN_VARIABLE, LOCKED_SPECS_VARIABLE, REDO_VARIABLE
from vidhi.core.context import PrContext
from vidhi.core.gap import BUILD_STEPS
from vidhi.core.github import Comment, GitHub, GitHubError
from vidhi.core.replan import Redo, Replan, replan, split_runs, tests_to_redo
from vidhi.core.team_message import working
from vidhi.services.plan import current_standing, plan_review_needed, waiting_revisions
from vidhi.services.plan_refusal import PLANS_FOLDER
from vidhi.services.team_post import post_team
from vidhi.services.test_dispute import disputes_of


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


def listed_tests(github: GitHub, pr: int) -> dict[str, str]:
    """The tests to redo that the pull request's plan lists."""
    head = github.pull_request(pr).head_sha
    listed: dict[str, str] = {}
    for path in github.changed_files(pr):
        if path.startswith(PLANS_FOLDER):
            listed.update(tests_to_redo(github.file_text(path, head) or ""))
    return listed


def redo_of(context: PrContext[GitHub], pr: int) -> Redo | None:
    """The redo of tests under way on this pull request, until they are frozen again."""
    comments = context.github.comments(pr)
    revised = replan_of(context, pr, comments)
    files = listed_tests(context.github, pr) if revised.cut else {}
    if not files:
        return None
    kept, old = split_runs(
        comments, revised.cut, redo=True, project=context.project.id, trusted=context.trusted
    )
    frozen = [str(r.fields["freeze"]) for r in old if r.fields.get("freeze")]
    if not frozen or any(r.fields.get("freeze") for r in kept):
        return None
    disputes = disputes_of(context, comments)
    # Only an approved plan gives permission; without plan review the owner still has to.
    listed = frozenset(files) if plan_review_needed(context.github, pr) else frozenset[str]()
    allowed = listed | disputes.excused
    base = context.github.pull_request(pr).base_sha
    return Redo(frozen[-1], files, base, allowed if not disputes.all_allowed else frozenset({"*"}))


def lock_for(
    context: PrContext[GitHub],
    pr: int,
    *,
    step: str,
    head: str,
    env: dict[str, str],
) -> Redo | None:
    """Name what this step may not push a change to, and give the redo of tests under way."""
    if step in BUILD_STEPS and "bug" not in context.github.pull_request(pr).labels:
        env[APPROVED_PLAN_VARIABLE] = head
        env[LOCKED_SPECS_VARIABLE] = "1"
    elif step == "tests" and plan_review_needed(context.github, pr):
        comments = context.github.comments(pr)
        if current_standing(context, pr=pr, comments=comments).record:
            env[APPROVED_PLAN_VARIABLE] = head
    if step not in (*BUILD_STEPS, "tests"):
        return None
    redo = redo_of(context, pr)
    if redo:
        env[REDO_VARIABLE] = redo.to_text()
    return redo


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
