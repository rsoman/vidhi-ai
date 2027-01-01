"""Asks the owner the team's questions, and strikes out the ones that are answered."""

from vidhi.core.choices import point_problems
from vidhi.core.constants import NEEDS_HUMAN_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.question_layout import Post, comment, section, strike_out, ticket_name
from vidhi.core.question_record import next_number, open_questions
from vidhi.core.questions import (
    ASKING_STEPS,
    Question,
    QuestionError,
    example,
    new_questions,
    numbered_from,
)
from vidhi.core.team_message import your_turn
from vidhi.services.choices import keep_back
from vidhi.services.parts import part_numbers
from vidhi.services.team_post import post_team

# The steps whose questions hold the work until the owner answers.
WAITING_STEPS = ("spec", "plan")


def ask(context: PrContext[GitHub], number: int, *, step: str, text: str) -> Outcome:
    """Ask the new questions together with those still open, in one comment on the issue or PR."""
    outcome = Outcome()
    try:
        new, details = _read(text, step)
    except QuestionError as error:
        outcome.code = 1
        outcome.warn(str(error))
        return outcome
    if step == "plan":
        choices = [question for question in new if question.options]
        new = [question for question in new if not question.options]
        if choices:
            keep_back(context, number, choices)
            outcome.say("The choices are challenged before the owner is asked. End the run now.")
            if not new:
                return outcome
    own = ("interview",) if step == "interview" else WAITING_STEPS
    asked = _asked(context, number, own)
    every = [c.body for c in _asked(context, number)]
    questions = [
        *open_questions(c.body for c in asked),
        *numbered_from(new, next_number(every)),
    ]
    if not questions:
        outcome.say("There is nothing to ask.")
        if not asked:
            _keep_count(context, number, comment([], Post(step, context.project.id, "")))
        return outcome
    where = ticket_name(context.github.ticket_title(number), number)
    post = Post(step, context.project.id, where, new=len(new), details=details)
    _post(context, number, questions, post)
    numbers = ", ".join(str(question.number) for question in questions)
    outcome.say(f"Asked the owner: {numbers}. End the run now and wait for the answers.")
    return outcome


def _read(text: str, step: str) -> tuple[list[Question], str]:
    """The questions handed over, or everything that is wrong with them in one message."""
    try:
        new, details = new_questions(text, designs=step == "plan")
        problems: list[str] = []
    except QuestionError as error:
        new, details, problems = list(error.found), "", [str(error)]
    if step == "plan":
        problems += point_problems(new)
    if problems:
        raise QuestionError("\n".join(problems))
    return new, details


def _post(context: PrContext[GitHub], number: int, questions: list[Question], post: Post) -> None:
    """Put the questions to the owner. An interview changes no label and shows no state."""
    if post.step == "interview":
        context.github.create_comment(number, comment(questions, post))
        return
    # The label first: with it the team waits for the owner, whatever happens after.
    context.github.add_labels(number, [NEEDS_HUMAN_LABEL])
    post_team(context.github, number, your_turn(comment(questions, post)))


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
    return example(_first_open(context, places))


def question_text(context: PrContext[GitHub], *places: int | None) -> str:
    """The open questions, numbered as they were asked, from the first of these issues or PRs that
    has any, or ""."""
    return "\n\n".join(section(question) for question in _first_open(context, places))


def open_spec_questions(context: PrContext[GitHub], number: int) -> list[int]:
    """The numbers of the spec step's questions on an issue that are not answered."""
    asked = _asked(context, number, ("spec",))
    return [question.number for question in open_questions(c.body for c in asked)]


def _first_open(context: PrContext[GitHub], places: tuple[int | None, ...]) -> list[Question]:
    """The open questions of the first place that has any."""
    for number in places:
        if number:
            asked = _asked(context, number, WAITING_STEPS)
            found = open_questions(c.body for c in asked)
            if found:
                return found
    return []


def _asked(
    context: PrContext[GitHub], number: int, steps: tuple[str, ...] = ASKING_STEPS
) -> list[Comment]:
    """The team's comments with numbered questions of these steps, oldest first."""
    return [
        found
        for found in context.github.comments(number)
        if found.author in context.trusted
        and any(
            marker.fields["step"] in steps
            for marker in read_markers(found.body, kind="questions", project=context.project.id)
        )
    ]
