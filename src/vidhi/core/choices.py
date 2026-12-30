"""Choices the plan step wants to ask: how one is kept back until it is challenged, and the
records of a plan run that may change the spec.
"""

import base64
import json
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import Any, cast

from vidhi.core.commands import REVISE_PLAN, RUN_NEXT, is_command
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment
from vidhi.core.parts import POINTS
from vidhi.core.questions import Question
from vidhi.core.run_record import read_run_records
from vidhi.core.spec_approval import counting_approvals

LETTERS = "abcdefghij"
# A recommended answer that names an option by its letter.
LETTER = re.compile(r"(?:option )?[a-j]\)?", re.IGNORECASE)
# A command with a numbered answer on it or on a line below.
ANSWER = re.compile(rf"(?:{re.escape(RUN_NEXT.word)}\s+|^)\d+\b", re.MULTILINE)


def point_problems(questions: Iterable[Question]) -> list[str]:
    """What the options of these plan questions do not say."""
    problems: list[str] = []
    for question in questions:
        if not question.options:
            if LETTER.fullmatch(question.recommended):
                problems.append(
                    f"Question {question.number} recommends an option by its letter and has no "
                    "options. Run the step again."
                )
            continue
        problems += [
            f"Option {letter} does not say {asked}. Run the step again."
            for letter, option in zip(LETTERS, question.options, strict=False)
            for key, (_, asked) in POINTS.items()
            if not option.get(key)
        ]
    return problems


def shown(question: Question, views: list[str]) -> str:
    """The numbered line of a choice, the four points of each option and what was said of them."""
    lines = [question.text()]
    for letter, option, view in zip(LETTERS, question.options, views, strict=False):
        lines += ["", f"**{letter}) {option.get('name', '')}**".replace(" **", "**")]
        lines += [f"- {title}: {option.get(key, '')}" for key, (title, _) in POINTS.items()]
        lines += [f"- The lead engineer: {view}"]
    return "\n".join(lines)


def kept_marker(project: str, questions: list[Question]) -> str:
    """The hidden line that holds choices until they are challenged."""
    data = json.dumps([asdict(question) for question in questions])
    packed = base64.urlsafe_b64encode(data.encode()).decode()
    return f"<!-- harness-choices v1 project={project} data={packed} -->"


@dataclass(frozen=True)
class Kept:
    """One comment that keeps choices back."""

    comment: int
    questions: tuple[Question, ...]


def kept_choices(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> list[Kept]:
    """The choices still waiting for their challenge. The owner replaces them with /revise-plan,
    or /run-next with words after it."""
    found: list[Kept] = []
    done = {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="choices-done", project=project)
    }
    for comment in comments:
        if comment.author not in trusted or comment.id in done:
            continue
        for marker in read_markers(comment.body, kind="choices", project=project):
            found.append(Kept(comment.id, _unpack(str(marker.fields["data"]))))
    replaced = max(
        (c.id for c in comments if is_approver_comment(c, approvers) and _replaces(c.body)),
        default=0,
    )
    return [kept for kept in found if kept.comment > replaced]


def _unpack(data: str) -> tuple[Question, ...]:
    """The questions held in a hidden line."""
    items = cast(list[dict[str, Any]], json.loads(base64.urlsafe_b64decode(data)))
    return tuple(
        Question(
            item["number"],
            item["question"],
            item["recommended"],
            item["why"],
            tuple(item["options"]),
        )
        for item in items
    )


def _replaces(body: str) -> bool:
    """Whether a command asks the plan step to start the choices over."""
    if is_command(body, REVISE_PLAN.word):
        return True
    return is_command(body, RUN_NEXT.word) and body.strip() != RUN_NEXT.word


def answer_owed(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> bool:
    """Whether an approver answered a question of the plan step and no plan run finished since."""
    asked = next(
        (
            c.id
            for c in comments
            if c.author in trusted
            for m in read_markers(c.body, kind="questions", project=project)
            if m.fields["step"] == "plan" and m.fields["count"]
        ),
        None,
    )
    if asked is None:
        return False
    ran = last_plan_run(comments, project=project, trusted=trusted)
    return any(
        c.id > max(asked, ran)
        and is_approver_comment(c, approvers)
        and is_command(c.body, RUN_NEXT.word)
        and ANSWER.search(c.body)
        for c in comments
    )


def last_plan_run(comments: list[Comment], *, project: str, trusted: frozenset[str]) -> int:
    """The id of the latest finished plan run, 0 when there is none."""
    found = [
        c.id
        for c in comments
        for r in read_run_records([c], project=project, trusted=trusted)
        if r.fields["step"] == "plan" and r.fields["outcome"] == "ok"
    ]
    return max(found, default=0)


@dataclass(frozen=True)
class Work:
    """A plan run that may change the spec: where it began, and the commit it began from."""

    comment: int
    commit: str


def open_work(comments: list[Comment], *, project: str, trusted: frozenset[str]) -> Work | None:
    """The spec change that no finished plan run has closed, from its first start."""
    ran = last_plan_run(comments, project=project, trusted=trusted)
    for comment in comments:
        if comment.id > ran and comment.author in trusted:
            for marker in read_markers(comment.body, kind="plan-work", project=project):
                return Work(comment.id, str(marker.fields["commit"]))
    return None


def lapsed_to(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> int:
    """Plan approvals up to this comment no longer count, after a criterion changed. Only one
    written after the spec was approved again counts."""
    lapse = max(
        (
            c.id
            for c in comments
            if c.author in trusted and read_markers(c.body, kind="plan-lapse", project=project)
        ),
        default=0,
    )
    if not lapse:
        return 0
    spec = counting_approvals(comments, project=project, trusted=trusted, approvers=approvers)
    return next((c.id for c in spec if c.id > lapse), comments[-1].id)
