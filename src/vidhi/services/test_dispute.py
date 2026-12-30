"""Puts the engineer's test dispute on the PR, and reads where the disputes stand."""

from vidhi.core.commands import ALLOW_TEST_CHANGE
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.paths import matches
from vidhi.core.team_message import your_turn
from vidhi.core.test_dispute import Standing, dispute_comment, dispute_standing, read_disputed


def raise_dispute(context: PrContext[GitHub], pr: int, text: str) -> Outcome:
    """Post one comment with each disputed test, its file and the change."""
    outcome = Outcome()
    try:
        tests = read_disputed(text)
    except ValueError as error:
        outcome.code = 1
        outcome.warn(str(error))
        return outcome
    wrong = [t.file for t in tests if not matches(t.file, context.project.tests)]
    if wrong:
        outcome.code = 1
        outcome.warn(f"Not a test file of this project: {', '.join(wrong)}")
        return outcome
    context.github.create_comment(pr, your_turn(dispute_comment(tests, project=context.project.id)))
    outcome.say("The dispute is on the PR. Stop now; the owner decides.")
    return outcome


def disputes_of(context: PrContext[GitHub], comments: list[Comment]) -> Standing:
    """Where the disputes in these comments stand."""
    return dispute_standing(
        comments, project=context.project.id, trusted=context.trusted, by=context.approvers
    )


def nothing_disputed(context: PrContext[GitHub], pr: int, comment: Comment) -> bool:
    """Whether a permission to change tests answers no dispute, so it starts no work."""
    if comment.body.split(maxsplit=1)[:1] != [ALLOW_TEST_CHANGE.word]:
        return False
    return not disputes_of(context, context.github.comments(pr)).resume
