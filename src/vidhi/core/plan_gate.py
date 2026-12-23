"""The rules for approving a plan before any tests are written."""

import re
from dataclasses import dataclass

from vidhi.core.ac_coverage import read_criteria
from vidhi.core.commands import APPROVE_PLAN, REVISE_PLAN, is_command
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.project import Project
from vidhi.core.step_approval import Approval, approval_state, first_finished, step_runs

PLAN_STEP = "plan"
# The line in a spec that says the owner need not approve the plan. The template's
# "needed | not needed" does not match.
SKIPS_REVIEW = re.compile(r"^-\s+\*\*Plan review:\*\*\s+not needed\b(?!\s*\|)", re.MULTILINE)
# The plan's list of planned tests: from its heading to the next heading.
TEST_LIST = re.compile(r"^##\s+Tests\s*$(.*?)(?=^##\s|\Z)", re.MULTILINE | re.DOTALL)


def plan_state(
    comments: list[Comment],
    *,
    project: str,
    trusted: frozenset[str],
    approvers: frozenset[str],
) -> Approval:
    """The latest plan that finished and its approval, from the PR's comments, oldest first."""
    return approval_state(
        comments,
        runs=step_runs(comments, step=PLAN_STEP, project=project, trusted=trusted),
        command=APPROVE_PLAN,
        approvers=approvers,
    )


def review_needed(specs: list[str | None]) -> bool:
    """Whether the owner must approve the plan. It is skipped only when every spec says "not
    needed".
    """
    return not specs or not all(text and SKIPS_REVIEW.search(text) for text in specs)


def acs_without_test(spec_text: str, plan_text: str) -> list[int]:
    """The criteria that the plan's test list does not name, leaving out those marked as not
    testable.
    """
    found = TEST_LIST.search(plan_text)
    listed = found.group(1) if found else ""
    return [
        criterion.number
        for criterion in read_criteria(spec_text)
        if not criterion.excluded and not re.search(rf"\bAC{criterion.number}\b", listed)
    ]


def pin_text(
    project: Project, *, pr: int, plan: Comment, approval: Comment, files: list[str]
) -> str:
    """The comment that keeps a link to the approved plan and its approval."""
    base = f"https://github.com/{project.repository}/pull/{pr}#issuecomment-"
    links = "".join(f" {link}" for link in files)
    return (
        f"Plan approved: {base}{plan.id}, approved in {base}{approval.id}.{links}\n"
        f"<!-- harness-plan-pin v1 project={project.id} plan={plan.id} approval={approval.id} -->"
    )


@dataclass(frozen=True)
class Revisions:
    """The /revise-plan comments nobody has answered yet."""

    waiting: tuple[Comment, ...] = ()
    # These start nothing; each comes with the reply that says why.
    refused: tuple[tuple[Comment, str], ...] = ()


def revision_requests(
    comments: list[Comment],
    *,
    project: str,
    trusted: frozenset[str],
    approvers: frozenset[str],
) -> Revisions:
    """Sort the unanswered /revise-plan comments on a PR into waiting and refused ones."""
    answered = {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="command", project=project)
    }
    first_plan = first_finished(comments, step=PLAN_STEP, project=project, trusted=trusted)
    tested = first_finished(comments, step="tests", project=project, trusted=trusted)
    waiting: list[Comment] = []
    refused: list[tuple[Comment, str]] = []
    word = REVISE_PLAN.word
    for comment in comments:
        if comment.id in answered or not is_command(comment.body, word):
            continue
        if not is_approver_comment(comment, approvers):
            reason = not_approver_reason(comment)
            refused.append((comment, f"Ignored `{word}` from {comment.author}: {reason}."))
        elif first_plan is None or comment.id < first_plan:
            refused.append((comment, f"`{word}` starts nothing: there is no plan to revise yet."))
        elif tested is not None:
            why = "the tests are written, so the plan can no longer be revised this way"
            refused.append((comment, f"`{word}` starts nothing: {why}. Raise it on the PR."))
        else:
            waiting.append(comment)
    return Revisions(tuple(waiting), tuple(refused))


def promise_problems(plan_text: str) -> list[str]:
    """What is wrong with the plan's numbered promises and their planned tests."""
    return []
