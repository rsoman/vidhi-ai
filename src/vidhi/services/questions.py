"""Asks the owner the team's questions, and strikes out the ones that are answered."""

from vidhi.core.choices import point_problems, with_options
from vidhi.core.constants import NEEDS_HUMAN_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.questions import (
    ASKING_STEPS,
    QuestionError,
    comment,
    example,
    new_questions,
    next_number,
    numbered_from,
    open_questions,
    strike_out,
)
from vidhi.core.team_message import your_turn
from vidhi.services.choices import keep_back
from vidhi.services.parts import part_numbers
from vidhi.services.team_post import post_team


def ask(context: PrContext[GitHub], number: int, *, step: str, text: str) -> Outcome:
    """Ask the new questions together with those still open, in one comment on the issue or PR."""
    outcome = Outcome()
    try:
        new = new_questions(text)
    except QuestionError as error:
        outcome.code = 1
        outcome.warn(str(error))
        return outcome
    if step == "plan":
        problems = point_problems(new)
        if problems:
            outcome.code = 1
            outcome.warn("\n".join(problems))
            return outcome
        choices = [question for question in new if question.options]
        new = [question for question in new if not question.options]
        if choices:
            keep_back(context, number, choices)
            outcome.say("The choices are challenged before the owner is asked. End the run now.")
            if not new:
                return outcome
    asked = _asked(context, number)
    bodies = [c.body for c in asked]
    questions = [*open_questions(bodies), *numbered_from(new, next_number(bodies))]
    if not questions:
        outcome.say("There is nothing to ask.")
        if asked:
            return outcome
    else:
        # The label first: with it the team waits for the owner, whatever happens after.
        context.github.add_labels(number, [NEEDS_HUMAN_LABEL])
    body = comment(questions, new=len(new), step=step, project=context.project.id)
    body = with_options(body, questions, bodies)
    if questions:
        post_team(context.github, number, your_turn(body))
    else:
        _keep_count(context, number, body)
    if questions:
        numbers = ", ".join(str(question.number) for question in questions)
        outcome.say(f"Asked the owner: {numbers}. End the run now and wait for the answers.")
    return outcome


def _keep_count(context: PrContext[GitHub], number: int, body: str) -> None:
    """Record how many questions were asked, in a comment that has no words for the owner."""
    context.github.create_comment(number, body)


def answered(context: PrContext[GitHub], number: int, numbers: list[int]) -> Outcome:
    """Strike out these questions wherever they were asked. Changes nothing when one is not open."""
    outcome = Outcome()
    asked = _asked(context, number)
    still_open = [question.number for question in open_questions(c.body for c in asked)]
    theirs = part_numbers(context, number) & set(numbers)
    if theirs:
        outcome.code = 1
        for n in sorted(theirs):
            outcome.warn(f"{n} is about a part of the plan, and only the owner answers it.")
        return outcome
    wrong = [n for n in numbers if n not in still_open]
    if wrong:
        outcome.code = 1
        listed = ", ".join(map(str, still_open)) or "none"
        for n in wrong:
            outcome.warn(f"{n} is not an open question. Open: {listed}.")
        return outcome
    for old in asked:
        body = strike_out(old.body, numbers)
        if body != old.body:
            context.github.update_comment(old.id, body)
    outcome.say(f"Struck out: {', '.join(map(str, numbers))}.")
    return outcome


def example_answer(context: PrContext[GitHub], *places: int | None) -> str:
    """An example answer to the open questions, from the first of these issues or PRs that has
    any, or ""."""
    for number in places:
        found = open_questions(c.body for c in _asked(context, number)) if number else []
        if found:
            return example(found)
    return ""


def question_text(context: PrContext[GitHub], *places: int | None) -> str:
    """The open questions, numbered as they were asked, from the first of these issues or PRs that
    has any, or ""."""
    for number in places:
        found = open_questions(c.body for c in _asked(context, number)) if number else []
        if found:
            return "\n".join(question.text() for question in found)
    return ""


def _asked(context: PrContext[GitHub], number: int) -> list[Comment]:
    """The team's comments with numbered questions, oldest first."""
    return [
        found
        for found in context.github.comments(number)
        if found.author in context.trusted
        and any(
            marker.fields["step"] in ASKING_STEPS
            for marker in read_markers(found.body, kind="questions", project=context.project.id)
        )
    ]
