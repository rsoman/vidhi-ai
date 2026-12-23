"""What harness-step does after a plan challenge: check that both questions are answered, and undo
the findings of a challenge that did not finish.
"""

from dataclasses import dataclass, field

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.ledger import Ledger, save_ledger
from vidhi.core.outcome import Outcome
from vidhi.core.written_answers import missing_answers
from vidhi.services.owner_commands import load_ledger

# Each heading the lead engineer's comment must have, with what is missing when it has no answer.
QUESTIONS = {
    "How this can fail": "The plan challenge does not say how the approach can fail.",
    "A simpler approach": (
        "The plan challenge does not say whether a simpler approach would remove the problem."
    ),
}


@dataclass(frozen=True)
class Before:
    """What to compare with after a step: the commit, the findings and the latest comment."""

    commit: str = ""
    findings: Ledger = field(default_factory=Ledger)
    last_comment: int = 0


def close_challenge(
    context: PrContext[GitHub], pr: int, *, before: Before, finished: bool
) -> Outcome | None:
    """Check a challenge and, when it is not complete, take back its findings and say so on the
    PR. None when Claude did not finish, so there was nothing to check."""
    checked = _check_answers(context, pr, before.last_comment) if finished else None
    if checked and not checked.code:
        return checked
    if load_ledger(context.github, context.project, pr) != before.findings:
        save_ledger(context.github, pr=pr, ledger=before.findings, project=context.project.id)
    note = "The plan challenge did not finish, so it recorded no findings."
    reasons = [line.text for line in checked.lines] if checked else []
    context.github.create_comment(pr, " ".join([note, *reasons]))
    return checked


def _check_answers(context: PrContext[GitHub], pr: int, last_comment: int) -> Outcome:
    """Check that one of the team's comments after last_comment answers both questions."""
    texts = [
        comment.body
        for comment in context.github.comments(pr)
        if comment.id > last_comment and comment.author in context.trusted
    ]
    outcome = Outcome()
    for heading in missing_answers(texts, list(QUESTIONS)):
        outcome.warn(QUESTIONS[heading])
        outcome.code = 1
    return outcome
