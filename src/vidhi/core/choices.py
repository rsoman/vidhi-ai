"""Choices the plan step wants to ask: how one is kept back until it is challenged, and the
records of a plan run that may change the spec.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from vidhi.core.commands import REVISE_PLAN, RUN_NEXT, is_command
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment
from vidhi.core.parts import POINTS, asked_questions
from vidhi.core.question_layout import LETTERS
from vidhi.core.question_record import open_questions, pack, unpack
from vidhi.core.questions import Question
from vidhi.core.run_record import read_run_records
from vidhi.core.spec_approval import counting_approvals
from vidhi.core.step_approval import first_finished


def point_problems(questions: Iterable[Question]) -> list[str]:
    """What the options of these plan questions do not say."""
    return [
        f"Question {question.number}: Option {letter} does not say {asked}. Run the step again."
        for question in questions
        for letter, option in zip(LETTERS, question.options, strict=False)
        for key, (_, asked) in POINTS.items()
        if not option.get(key)
    ]


def kept_marker(project: str, questions: list[Question]) -> str:
    """The hidden line that holds choices until they are challenged."""
    packed = pack(questions)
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
            found.append(Kept(comment.id, unpack(str(marker.fields["data"]))))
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
    found = open_questions(bodies)
    return any(q.legacy or (q.options and q.lettered) for q in found)


def choice_pending(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> bool:
    """Whether a choice still waits, for its challenge or for the owner's answer."""
    kept = kept_choices(comments, project=project, trusted=trusted, approvers=approvers)
    return bool(kept) or open_choice(comments, project=project, trusted=trusted)


def _asks_for_the_plan(body: str, project: str) -> bool:
    """Whether a comment asks questions of the plan step."""
    markers = read_markers(body, kind="questions", project=project)
    return any(marker.fields["step"] == "plan" for marker in markers)


def open_plan_questions(
    comments: list[Comment], *, project: str, trusted: frozenset[str]
) -> tuple[int, ...]:
    """The numbers of the plan step's open questions, those about a part left out."""
    asked = asked_questions(comments, project=project, trusted=trusted)
    parts = {question.number for question in asked.values()}
    bodies = [
        c.body for c in comments if c.author in trusted and _asks_for_the_plan(c.body, project)
    ]
    return tuple(q.number for q in open_questions(bodies) if q.number not in parts)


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
