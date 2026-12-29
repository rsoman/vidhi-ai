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
# The hidden line on the comment that says which parts a plan misses.
INCOMPLETE_KIND = "plan-incomplete"
# The line in a spec that says the owner need not approve the plan. The template's
# "needed | not needed" does not match.
SKIPS_REVIEW = re.compile(r"^-\s+\*\*Plan review:\*\*\s+not needed\b(?!\s*\|)", re.MULTILINE)
# The plan's list of planned tests: from its heading to the next heading.
TEST_LIST = re.compile(r"^##\s+Tests\s*$(.*?)(?=^##\s|\Z)", re.MULTILINE | re.DOTALL)
# The plan's numbered promises: from their heading to the next heading, and one promise's number.
PROMISES = re.compile(r"^##\s+Promises\s*$(.*?)(?=^##\s|\Z)", re.MULTILINE | re.DOTALL)
PROMISE_NUMBER = re.compile(r"^(\d+)\.\s", re.MULTILINE)
# A line of the test list: what it is for, a colon, then the test or the reason there is none.
TEST_LINE = re.compile(r"^\s*[-*]\s+([^:\n]+):[ \t]*\S", re.MULTILINE)


def plan_state(
    comments: list[Comment],
    *,
    project: str,
    trusted: frozenset[str],
    approvers: frozenset[str],
    after: int = 0,
) -> Approval:
    """The latest plan that finished and its approval, from the PR's comments, oldest first. An
    approval must also come after the comment with the id `after`."""
    return approval_state(
        comments,
        runs=step_runs(comments, step=PLAN_STEP, project=project, trusted=trusted),
        command=APPROVE_PLAN,
        approvers=approvers,
        after=after,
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


# Exempt from the argument limit: each is one part of the saved comment.
def pin_text(  # noqa: PLR0913
    project: Project,
    *,
    pr: int,
    plan: Comment,
    approval: Comment,
    head: str,
    paths: list[str],
) -> str:
    """The comment that keeps a link to the approved plan and its approval."""
    base = f"https://github.com/{project.repository}/pull/{pr}#issuecomment-"
    blob = f"https://github.com/{project.repository}/blob/{head}/"
    links = "".join(f" {blob}{path}" for path in paths)
    return (
        f"Plan approved: {base}{plan.id}, approved in {base}{approval.id}.{links}\n"
        f"<!-- harness-plan-pin v1 project={project.id} plan={plan.id} approval={approval.id} "
        f"head={head} files={','.join(paths)} -->"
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
    # A plan refused for missing parts is there to revise, though no run of it finished.
    refused_plans = (
        c.id
        for c in comments
        if c.author in trusted and read_markers(c.body, kind=INCOMPLETE_KIND, project=project)
    )
    known = [*refused_plans, *([first_plan] if first_plan else [])]
    first_plan = min(known) if known else None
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
    section = PROMISES.search(plan_text)
    numbers = PROMISE_NUMBER.findall(section.group(1)) if section else []
    if not numbers:
        return ["The plan has no numbered promises under `## Promises`."]
    found = TEST_LIST.search(plan_text)
    tested = " ".join(TEST_LINE.findall(found.group(1))) if found else ""
    return [
        f"The plan has no planned test for promise {number}. Add one, or say why none is possible."
        for number in numbers
        if not re.search(rf"\bpromise {number}\b", tested, re.IGNORECASE)
    ]
