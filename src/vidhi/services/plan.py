"""What harness-step does around the plan gate: read the specs, check the plan the engineer wrote,
answer an early approval, and record which plan was approved.
"""

from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.commands import APPROVE_PLAN, REVISE_PLAN
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.plan_gate import (
    PLAN_STEP,
    Revisions,
    acs_without_test,
    pin_text,
    plan_state,
    review_needed,
    revision_requests,
)
from vidhi.core.step_approval import first_finished
from vidhi.services.design_comments import unanswered_approvals

PLANS_FOLDER = "docs/plans/"


def plan_review_needed(github: GitHub, pr: int) -> bool:
    """Whether the specs on the PR, as they are now, ask the owner to approve the plan."""
    head = github.pull_request(pr).head_sha
    specs = [path for path in github.changed_files(pr) if SPEC_FILE.match(path)]
    return review_needed([github.file_text(path, head) for path in specs])


def reply_to_empty_plan_approvals(
    context: PrContext[GitHub], *, pr: int, comments: list[Comment]
) -> None:
    """Answer each approver's /approve-plan written before any plan was, once."""
    waiting = unanswered_approvals(context, comments=comments, command=APPROVE_PLAN)
    project = context.project.id
    first = first_finished(comments, step=PLAN_STEP, project=project, trusted=context.trusted)
    for comment in waiting:
        if first is None or comment.id < first:
            context.github.create_comment(
                pr,
                f"`{APPROVE_PLAN.word}` from {comment.author} counts for nothing: no plan had "
                f"been written when it was posted.\n"
                f"<!-- harness-command v1 project={project} comment={comment.id} -->",
            )


def waiting_revisions(context: PrContext[GitHub], comments: list[Comment]) -> Revisions:
    """The /revise-plan comments on the PR that are not answered yet."""
    return revision_requests(
        comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )


def reply_to_refused_revisions(
    context: PrContext[GitHub], *, pr: int, comments: list[Comment]
) -> Revisions:
    """Answer each request that starts nothing, once, and return all the unanswered ones."""
    revisions = waiting_revisions(context, comments)
    for comment, reply in revisions.refused:
        marker = _answered_marker(context.project.id, comment)
        context.github.create_comment(pr, f"{reply}\n{marker}")
    return revisions


def mark_revisions_answered(
    context: PrContext[GitHub], *, pr: int, waiting: tuple[Comment, ...]
) -> None:
    """Record that the plan run which just finished answered these requests."""
    if not waiting:
        return
    names = ", ".join(sorted({comment.author for comment in waiting}))
    markers = "\n".join(_answered_marker(context.project.id, comment) for comment in waiting)
    context.github.create_comment(
        pr, f"The plan answers `{REVISE_PLAN.word}` from {names}.\n{markers}"
    )


def _answered_marker(project: str, comment: Comment) -> str:
    """The hidden line that says a command was answered."""
    return f"<!-- harness-command v1 project={project} comment={comment.id} -->"


def pin_approved_plan(context: PrContext[GitHub], *, pr: int, comments: list[Comment]) -> None:
    """Record on the PR which plan was approved, once for each approval."""
    project = context.project.id
    state = plan_state(
        comments, project=project, trusted=context.trusted, approvers=context.approvers
    )
    if state.version is None or state.approval is None:
        return
    pinned = {
        (marker.fields["plan"], marker.fields["approval"])
        for comment in comments
        if comment.author in context.trusted
        for marker in read_markers(comment.body, kind="plan-pin", project=project)
    }
    if (state.version.id, state.approval.id) in pinned:
        return
    blob = f"https://github.com/{context.project.repository}/blob/"
    head = context.github.pull_request(pr).head_sha
    files = [
        f"{blob}{head}/{path}"
        for path in context.github.changed_files(pr)
        if path.startswith(PLANS_FOLDER)
    ]
    text = pin_text(
        context.project, pr=pr, plan=state.version, approval=state.approval, files=files
    )
    context.github.create_comment(pr, text)


def check_plan(github: GitHub, pr: int, repo: Path, *, before: str) -> Outcome:
    """Check what the plan step left behind: only plans changed, and every criterion has a test.

    before is the checkout's commit when the step started. Problems are posted on the PR and fail
    the step, so the plan cannot be approved.
    """
    changed = run_git(repo, "diff", "--name-only", "-z", before).split("\0")
    problems = [
        f"The plan step may only change plans, but it changed {path}."
        for path in changed
        if path and not path.startswith(PLANS_FOLDER)
    ]
    specs = [path for path in github.changed_files(pr) if SPEC_FILE.match(path)]
    for spec in specs:
        problems += _test_list_problems(repo, spec)
    if not problems:
        return Outcome()
    message = "The plan is not ready for review:\n\n" + "\n".join(f"- {p}" for p in problems)
    github.create_comment(pr, message)
    outcome = Outcome(code=1)
    outcome.warn(message)
    return outcome


def _test_list_problems(repo: Path, spec: str) -> list[str]:
    """What is wrong with the test list of this spec's plan."""
    found = SPEC_FILE.match(spec)
    number = found.group(1) if found else ""
    plans = sorted((repo / PLANS_FOLDER).glob(f"{number}-*.md"))
    if not plans or not (repo / spec).is_file():
        return [f"There is no plan for {spec} in {PLANS_FOLDER}."]
    missing = acs_without_test(
        (repo / spec).read_text(encoding="utf-8"), plans[0].read_text(encoding="utf-8")
    )
    if not missing:
        return []
    names = ", ".join(f"AC{n}" for n in missing)
    return [f"{plans[0].name} has no planned test: {names}."]
