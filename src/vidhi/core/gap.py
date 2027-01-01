"""A gap in the plan: a choice the build may not make, and the owner's answer to it."""

import json
from dataclasses import dataclass
from typing import Any, cast

from vidhi.core.commands import REVISE_PLAN, RUN_NEXT, is_command
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.next_step import Stop
from vidhi.core.owner import is_approver_comment
from vidhi.core.question_layout import choice_line
from vidhi.core.questions import Question, QuestionError, new_questions
from vidhi.core.run_record import read_run_records
from vidhi.core.team_message import your_turn

# The steps that change code after the tests are written, and so may meet a gap.
BUILD_STEPS = ("implement", "fix", "triage")


@dataclass(frozen=True)
class Gap:
    """One gap as the engineer reports it."""

    question: Question
    # A new technology or a choice only the owner can make, so the builder may not decide it.
    costly: bool


@dataclass(frozen=True)
class GapStanding:
    """Where the gaps of one pull request stand."""

    waiting: bool = False
    costly: bool = False
    # The step to run again because the owner told the builder to decide.
    resume: str = ""
    # The comments of the fix rounds that a gap stopped, which use up no round.
    returned_runs: frozenset[int] = frozenset()


def read_gap(text: str) -> Gap:
    """The gap in the engineer's report, or QuestionError saying what is missing."""
    try:
        given: Any = json.loads(text)
    except json.JSONDecodeError as error:
        raise QuestionError(f"The report is not valid JSON: {error}") from None
    if not isinstance(given, dict):
        raise QuestionError("Report one gap, as one JSON object.")
    fields = cast(dict[str, Any], given)
    found, _ = new_questions(json.dumps([fields]), designs=False)
    return Gap(found[0], bool(fields.get("costly")))


def gap_comment(gap: Gap, *, project: str, pr: int) -> str:
    """The comment that asks about a gap, readable by someone who lost the thread."""
    asked = gap.question
    answer = f"Comment `{REVISE_PLAN.word}` with your answer"
    decide = "" if gap.costly else f", or `{RUN_NEXT.word}` to let the builder decide"
    why = f", {asked.why}" if asked.why else ""
    body = "\n\n".join(
        [
            f"**1 answer needed:** {asked.question}\nRecommended: `{asked.recommended}`{why}",
            f"**Where we are:** the build of pull request #{pr} stopped at a gap in its plan, a "
            "choice the plan does not make. After your answer the build goes on.",
            f"**The problem:** {asked.problem}",
            f"**For example:** {asked.example}",
            "\n".join(choice_line(choice) for choice in asked.choices),
            f"{answer}{decide}.",
        ]
    )
    marker = f"<!-- harness-gap v1 project={project} costly={'yes' if gap.costly else 'no'} -->"
    return your_turn(f"{body}\n{marker}")


def gap_stop(costly: bool) -> Stop:
    """What the pipeline says while a gap waits: one pointer to the question."""
    decide = "" if costly else f", or `{RUN_NEXT.word}` to let the builder decide"
    action = f"Answer the question on the pull request with `{REVISE_PLAN.word}`{decide}."
    return Stop((action,), "The build stopped at a gap in the plan.", then="itself")


@dataclass
class _Reported:
    """One gap comment and what came after it."""

    costly: bool
    runs: list[tuple[str, str, int]]
    # "" while the owner has not answered, then "decide" or "revise".
    answer: str = ""


def gap_standing(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> GapStanding:
    """Read the gaps, the build runs after them and the owner's answers, oldest first."""
    gaps: list[_Reported] = []
    for comment in comments:
        if is_approver_comment(comment, approvers):
            _answer(gaps, comment.body)
        elif comment.author in trusted:
            for marker in read_markers(comment.body, kind="gap", project=project):
                gaps.append(_Reported(marker.fields["costly"] == "yes", []))
            for run in read_run_records([comment], project=project, trusted=trusted):
                step = str(run.fields["step"])
                if step in BUILD_STEPS:
                    for gap in gaps:
                        gap.runs.append((step, str(run.fields["outcome"]), comment.id))
    return _standing(gaps)


def _answer(gaps: list[_Reported], body: str) -> None:
    """Give an approver's comment to each gap it answers."""
    for gap in gaps:
        # A revision wins, also after the builder was first told to decide.
        if is_command(body, REVISE_PLAN.word):
            gap.answer = "revise"
        elif not gap.answer and is_command(body, RUN_NEXT.word) and not gap.costly:
            gap.answer = "decide"


def _standing(gaps: list[_Reported]) -> GapStanding:
    """Sum up the gaps. Only the latest can wait or need its step run again."""
    returned = frozenset(g.runs[0][2] for g in gaps if g.runs and g.runs[0][0] == "fix")
    if not gaps:
        return GapStanding()
    latest = gaps[-1]
    resume = ""
    # The first run after a gap is the one that reported it.
    decided = latest.answer == "decide" and latest.runs
    if decided and not any(outcome == "ok" for _, outcome, _ in latest.runs[1:]):
        resume = latest.runs[0][0]
    return GapStanding(not latest.answer, latest.costly, resume, returned)
