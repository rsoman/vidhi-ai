"""Keeps the plan step's choices back, and asks them once the lead engineer judged each option."""

from dataclasses import replace

from vidhi.core.choices import Kept, kept_choices, kept_marker
from vidhi.core.constants import NEEDS_HUMAN_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.parts import POINTS, line
from vidhi.core.question_layout import LETTERS, Post, comment, ticket_name
from vidhi.core.question_record import next_number
from vidhi.core.questions import Question, numbered_from
from vidhi.core.steps import CHOICE_CHALLENGE
from vidhi.core.team_message import working, your_turn
from vidhi.core.written_answers import answer, missing_answers
from vidhi.services.team_post import post_team

CHALLENGING = "The options are being challenged before you are asked."
NOT_CHALLENGED = "The options were not challenged. Comment `/run-next` to try again."


def keep_back(context: PrContext[GitHub], pr: int, choices: list[Question]) -> None:
    """Hold these choices on the PR until they are challenged."""
    earlier = waiting_choices(context, context.github.comments(pr))
    every = [question for one in earlier for question in one.questions] + choices
    marker = kept_marker(context.project.id, every)
    done = [_done(context.project.id, one.comment) for one in earlier]
    post_team(context.github, pr, working("\n".join([CHALLENGING, marker, *done])))


def waiting_choices(context: PrContext[GitHub], comments: list[Comment]) -> list[Kept]:
    """The choices on this PR that still wait for their challenge."""
    return kept_choices(
        comments,
        project=context.project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    )


def choice_notice(context: PrContext[GitHub], step: str, comments: list[Comment]) -> str:
    """The waiting choices in plain words, for the step that judges them."""
    if step != CHOICE_CHALLENGE:
        return ""
    questions = [q for one in waiting_choices(context, comments) for q in one.questions]
    lines = ["", "", "The choices to judge:"]
    for number, question in enumerate(questions, 1):
        lines += ["", f"Choice {number}: {question.question}"]
        lines += [f"Recommended: {question.recommended}, {question.why}"]
        lines += [f"The problem: {question.problem}", f"For example: {question.example}"]
        for letter, option in zip(LETTERS, question.options, strict=False):
            lines += [f"### Choice {number} option {letter}: {option.get('name', '')}"]
            lines += [f"- {title}: {option.get(key, '')}" for key, (title, _) in POINTS.items()]
    return "\n".join(lines)


def close_choice_challenge(
    context: PrContext[GitHub], pr: int, *, last_comment: int, finished: bool
) -> Outcome:
    """Ask the choices with what the lead engineer said of each option, or say why not."""
    comments = context.github.comments(pr)
    kept = waiting_choices(context, comments)
    questions = [question for one in kept for question in one.questions]
    headings = [
        [f"Choice {number} option {letter}" for letter, _ in zip(LETTERS, q.options, strict=False)]
        for number, q in enumerate(questions, 1)
    ]
    texts = [c.body for c in comments if c.id > last_comment and c.author in context.trusted]
    every = [heading for one in headings for heading in one]
    if not finished or missing_answers(texts, every):
        failed = f"<!-- harness-choices-failed v1 project={context.project.id} -->"
        post_team(context.github, pr, your_turn(f"{NOT_CHALLENGED}\n{failed}"))
        outcome = Outcome(code=1)
        outcome.warn(NOT_CHALLENGED)
        return outcome
    numbered = numbered_from(
        questions, next_number(c.body for c in comments if c.author in context.trusted)
    )
    views = [
        [
            " ".join(max((answer(text, heading) for text in texts), key=len).split())
            for heading in one
        ]
        for one in headings
    ]
    judged = [
        replace(
            q, options=tuple({**o, "view": line(v)} for o, v in zip(q.options, said, strict=False))
        )
        for q, said in zip(numbered, views, strict=True)
    ]
    where = ticket_name(context.github.ticket_title(pr), pr)
    body = comment(judged, Post("plan", context.project.id, where, new=len(judged)))
    done = "\n".join(_done(context.project.id, one.comment) for one in kept)
    context.github.add_labels(pr, [NEEDS_HUMAN_LABEL])
    post_team(context.github, pr, your_turn(f"{body}\n{done}"))
    return Outcome()


def _done(project: str, comment_id: int) -> str:
    """The hidden line that says a kept list was dealt with."""
    return f"<!-- harness-choices-done v1 project={project} comment={comment_id} -->"
