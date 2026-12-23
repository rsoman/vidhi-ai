"""Checks that a step's comment answered the questions that step must answer."""

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.written_answers import missing_answers

# Each heading a comment must have, with the message when there is no answer under it.
CHALLENGE_QUESTIONS = {
    "How this can fail": "The plan challenge does not say how the approach can fail.",
    "A simpler approach": (
        "The plan challenge does not say whether a simpler approach would remove the problem."
    ),
}
TRIAGE_QUESTIONS = {
    "Simplest fix": "The triage does not say the simplest fix for the whole kind of problem.",
    "How it can fail": "The triage does not say how the fix can fail.",
}


def check_answers(
    context: PrContext[GitHub], number: int, questions: dict[str, str], *, last_comment: int
) -> Outcome:
    """Check that one of the team's comments after last_comment answers every question."""
    texts = [
        comment.body
        for comment in context.github.comments(number)
        if comment.id > last_comment and comment.author in context.trusted
    ]
    outcome = Outcome()
    for heading in missing_answers(texts, list(questions)):
        outcome.warn(questions[heading])
        outcome.code = 1
    return outcome
