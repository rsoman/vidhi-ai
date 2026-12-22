"""The rules of the plan gate: is the latest plan approved, does the spec ask for approval, and
does the plan have a test for every criterion.

This module only reads text and comments it is given.
"""

import re

from vidhi.core.ac_coverage import read_criteria
from vidhi.core.commands import APPROVE_PLAN
from vidhi.core.github import Comment
from vidhi.core.project import Project
from vidhi.core.step_approval import Approval, approval_state, step_runs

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
    """Whether the owner must approve the plan, from the text of each spec on the PR.

    Only skipped when there is a spec and every one says "not needed". A spec that cannot be read
    (None) or says nothing needs the approval, so that in doubt the owner sees the plan.
    """
    return not specs or not all(text and SKIPS_REVIEW.search(text) for text in specs)


def acs_without_test(spec_text: str, plan_text: str) -> list[int]:
    """The numbers of the spec's criteria that the plan's test list does not name.

    A criterion marked as not testable by a scenario needs no planned test.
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
    """The pin comment: links to the approved plan, its files and the approval, and a marker.

    files are the links to the plan files.
    """
    base = f"https://github.com/{project.repository}/pull/{pr}#issuecomment-"
    links = "".join(f" {link}" for link in files)
    return (
        f"Plan approved: {base}{plan.id}, approved in {base}{approval.id}.{links}\n"
        f"<!-- harness-plan-pin v1 project={project.id} plan={plan.id} approval={approval.id} -->"
    )


def revision_requests(comments: list[Comment]) -> list[Comment]:
    """The revision requests that are waiting."""
    raise NotImplementedError
