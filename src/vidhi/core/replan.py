"""A plan revised after the tests: which build runs no longer count, and which tests to redo."""

import json
import re
from dataclasses import dataclass, field

from vidhi.core.commands import REVISE_PLAN, is_command
from vidhi.core.github import Comment
from vidhi.core.markers import Marker
from vidhi.core.owner import is_approver_comment
from vidhi.core.run_record import read_run_records
from vidhi.core.step_approval import first_finished, step_runs
from vidhi.core.steps import PAGE_STATUS

# The stages that build on a plan, so a revised one makes their earlier runs out of date.
BUILD_STAGES = ("implement", "review", "qa", PAGE_STATUS)
# The stages that write and review tests, out of date only when the plan lists tests to redo.
TEST_STAGES = ("tests", "review-tests")
# The plan's list of tests to redo, from its heading to the next heading, and one line of it.
REDO_LIST = re.compile(r"^##\s+Tests to redo\s*$(.*?)(?=^##\s|\Z)", re.MULTILINE | re.DOTALL)
REDO_LINE = re.compile(r"^\s*[-*]\s+`?([^`:\n]+?)`?\s*:\s*(change|remove|add)\b", re.MULTILINE)


@dataclass(frozen=True)
class Replan:
    """Where revising the plan after the tests stands."""

    # How often an approver asked for a revision after the tests.
    revisions: int = 0
    # A revision is waiting, or the revised plan is not approved yet.
    replanning: bool = False
    # The comment from which the revised plan holds; build runs before it no longer count.
    cut: int = 0


def revisions_after_tests(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> list[int]:
    """The ids of the /revise-plan comments an approver wrote after the tests were written."""
    tested = first_finished(comments, step="tests", project=project, trusted=trusted)
    if tested is None:
        return []
    return [
        comment.id
        for comment in comments
        if comment.id > tested
        and is_command(comment.body, REVISE_PLAN.word)
        and is_approver_comment(comment, approvers)
    ]


# Exempt from the argument limit: each is a separate fact about the PR or who counts on it.
def replan(  # noqa: PLR0913
    comments: list[Comment],
    *,
    project: str,
    trusted: frozenset[str],
    approvers: frozenset[str],
    approval: Comment | None,
    plan_review: bool,
    waiting: bool,
) -> Replan:
    """Work out the revision. approval is the one that counts for the plan as it reads now, and
    waiting is whether a request is still unanswered."""
    asked = revisions_after_tests(comments, project=project, trusted=trusted, approvers=approvers)
    if not asked:
        return Replan()
    if waiting or (plan_review and approval is None):
        return Replan(len(asked), replanning=True)
    if plan_review:
        # An unchanged plan keeps its old approval, so nothing is out of date.
        cut = approval.id if approval and approval.id > asked[0] else 0
    else:
        runs = step_runs(comments, step="plan", project=project, trusted=trusted)
        done = [c.id for c, end in runs if end == "ok" and c.id > asked[0]]
        cut = done[-1] if done else 0
    return Replan(len(asked), cut=cut)


def split_runs(
    comments: list[Comment], cut: int, *, redo: bool, project: str, trusted: frozenset[str]
) -> tuple[list[Marker], list[Marker]]:
    """The run records that still count, and those the revised plan made out of date."""
    stages = (*BUILD_STAGES, *TEST_STAGES) if redo else BUILD_STAGES
    kept: list[Marker] = []
    old: list[Marker] = []
    for comment in comments:
        for record in read_run_records([comment], project=project, trusted=trusted):
            if record.fields["step"] == "walkthrough":
                continue
            out = comment.id <= cut and record.fields["step"] in stages
            (old if out else kept).append(record)
    return kept, old


def tests_to_redo(plan_text: str) -> dict[str, str]:
    """The test files the plan lists, each with change, remove or add."""
    found = REDO_LIST.search(plan_text)
    return dict(REDO_LINE.findall(found.group(1))) if found else {}


@dataclass(frozen=True)
class Redo:
    """A redo of tests under way: the commit they were frozen at and what the plan lists."""

    freeze: str
    files: dict[str, str] = field(default_factory=dict[str, str])
    # The default branch's commit, whose own test changes do not count.
    base: str = ""
    # The frozen test files that may change with no further permission.
    allowed: frozenset[str] = frozenset()

    def to_text(self) -> str:
        """The redo as one line of text, to hand to the step's commands."""
        data = {"freeze": self.freeze, "base": self.base, "files": self.files}
        return json.dumps({**data, "allowed": sorted(self.allowed)})


def read_redo(text: str) -> Redo | None:
    """The redo a line of text holds, or None when there is none."""
    if not text:
        return None
    data = json.loads(text)
    allowed = frozenset[str](data.get("allowed", ()))
    return Redo(str(data["freeze"]), data.get("files", {}), str(data.get("base", "")), allowed)
