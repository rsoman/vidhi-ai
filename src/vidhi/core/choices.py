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
from vidhi.core.questions import Question, open_questions
from vidhi.core.run_record import read_run_records
from vidhi.core.spec_approval import counting_approvals
from vidhi.core.step_approval import first_finished

LETTERS = "abcdefghij"
# A recommended answer that names an option by its letter.
LETTER = re.compile(r"(?:option )?[a-j]\)?", re.IGNORECASE)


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
    # Before there is a plan, /revise-plan starts nothing.
    planned = first_finished(comments, step="plan", project=project, trusted=trusted) is not None
    asking = [c for c in comments if c.author in trusted and _asks_for_the_plan(c.body, project)]
    # After a challenge that did not finish, any words replace the choice: it is the way out.
    failed = _latest(comments, project=project, trusted=trusted, kind="choices-failed")
    replaced = max(
        (
            c.id
            for c in comments
            if is_approver_comment(c, approvers)
            and _replaces(
                c.body,
                planned=planned or _after(failed, found, c.id),
                open_before=not _after(failed, found, c.id) and _open_before(asking, c.id),
            )
        ),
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


def _replaces(body: str, *, planned: bool, open_before: bool) -> bool:
    """Whether a command asks the plan step to start the choices over. A numbered answer, or any
    answer while another question is open, is about that question and not the kept choice."""
    if is_command(body, REVISE_PLAN.word):
        return planned
    words = _words(body)
    return bool(words) and not words[0].isdigit() and not open_before


def _after(failed: int, kept: list[Kept], comment_id: int) -> bool:
    """Whether a comment came after the challenge of a waiting choice failed."""
    return any(one.comment < failed < comment_id for one in kept)


def _latest(comments: list[Comment], *, project: str, trusted: frozenset[str], kind: str) -> int:
    """The id of the latest team comment with this hidden line, 0 when none has it."""
    found = [
        c.id
        for c in comments
        if c.author in trusted and read_markers(c.body, kind=kind, project=project)
    ]
    return max(found, default=0)


def _open_before(asking: list[Comment], comment_id: int) -> bool:
    """Whether a question of the plan step was open when this comment was written."""
    return bool(open_questions(c.body for c in asking if c.id < comment_id))


def _words(body: str) -> str:
    """What an approver wrote after /run-next, "" for any other comment."""
    if not is_command(body, RUN_NEXT.word):
        return ""
    return body.strip()[len(RUN_NEXT.word) :].strip()


def answer_owed(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> bool:
    """Whether an approver wrote something after /run-next that a plan run must still read: an
    answer to an open question of the plan step, or other words for a choice it asked."""
    ran = last_plan_run(comments, project=project, trusted=trusted)
    used = last_plan_run(comments, project=project, trusted=trusted, outcomes=("ok", "asked"))
    mine = [c for c in comments if c.author in trusted]
    asking = [c for c in mine if _asks_for_the_plan(c.body, project)]
    kept = [c.id for c in mine if read_markers(c.body, kind="choices", project=project)]
    if not (open_questions(c.body for c in asking) or any(i > ran for i in kept)):
        return False
    first = min([c.id for c in asking] + kept, default=0)
    return any(
        c.id > max(first, used)
        and is_approver_comment(c, approvers)
        and (_words(c.body) or is_command(c.body, REVISE_PLAN.word))
        for c in comments
    )


def open_choice(comments: list[Comment], *, project: str, trusted: frozenset[str]) -> bool:
    """Whether a choice of the plan step still waits for the owner's answer."""
    bodies = [
        c.body for c in comments if c.author in trusted and _asks_for_the_plan(c.body, project)
    ]
    return any(_block(question, bodies) for question in open_questions(bodies))


def choice_pending(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> bool:
    """Whether a choice still waits, for its challenge or for the owner's answer."""
    kept = kept_choices(comments, project=project, trusted=trusted, approvers=approvers)
    return bool(kept) or open_choice(comments, project=project, trusted=trusted)


def with_options(body: str, questions: Iterable[Question], bodies: list[str]) -> str:
    """The comment with each question that is a choice shown with its options again."""
    for question in questions:
        block = _block(question, bodies)
        if block and block not in body:
            body = body.replace(question.text(), block)
    return body


def _block(question: Question, bodies: list[str]) -> str:
    """The question as it was first shown with its options, "" when it is no choice."""
    pattern = re.escape(question.text()) + r"(?:\n\n\*\*[a-j]\).*(?:\n- .*)+)+"
    for body in bodies:
        found = re.search(pattern, body.replace("\r\n", "\n"))
        if found:
            return found.group(0)
    return ""


def _asks_for_the_plan(body: str, project: str) -> bool:
    """Whether a comment asks questions of the plan step."""
    markers = read_markers(body, kind="questions", project=project)
    return any(marker.fields["step"] == "plan" for marker in markers)


def last_plan_run(
    comments: list[Comment],
    *,
    project: str,
    trusted: frozenset[str],
    outcomes: tuple[str, ...] = ("ok",),
) -> int:
    """The id of the latest plan run that ended in one of these ways, 0 when there is none."""
    found = [
        c.id
        for c in comments
        for r in read_run_records([c], project=project, trusted=trusted)
        if r.fields["step"] == "plan" and r.fields["outcome"] in outcomes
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


def plan_lapse(comments: list[Comment], *, project: str, trusted: frozenset[str]) -> int:
    """The latest comment that says a criterion changed in a plan run, 0 when none does."""
    return _latest(comments, project=project, trusted=trusted, kind="plan-lapse")


def lapsed_to(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> int:
    """Plan approvals up to this comment no longer count, after a criterion changed. Only one
    written after the spec was approved again counts."""
    lapse = plan_lapse(comments, project=project, trusted=trusted)
    if not lapse:
        return 0
    spec = counting_approvals(comments, project=project, trusted=trusted, approvers=approvers)
    return next((c.id for c in spec if c.id > lapse), comments[-1].id)
