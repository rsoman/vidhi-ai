"""What harness-step does after a plan challenge: check that both questions are answered, and undo
the findings of a challenge that did not finish.
"""

from dataclasses import dataclass, field

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.ledger import Ledger, save_ledger
from vidhi.core.outcome import Outcome
from vidhi.services.answer_check import CHALLENGE_QUESTIONS, check_answers
from vidhi.services.owner_commands import load_ledger
from vidhi.services.update_branch import Merge


@dataclass(frozen=True)
class Before:
    """What to compare with after a step: the commit, the findings, the latest
    comment and the branch."""

    commit: str = ""
    findings: Ledger = field(default_factory=Ledger)
    last_comment: int = 0
    branch: str = ""
    # The merge the update step started.
    merge: Merge | None = None


def close_challenge(
    context: PrContext[GitHub], pr: int, *, before: Before, finished: bool
) -> Outcome | None:
    """Check a challenge and, when it is not complete, take back its findings and say so on the
    PR. None when Claude did not finish, so there was nothing to check."""
    checked = None
    if finished:
        checked = check_answers(context, pr, CHALLENGE_QUESTIONS, last_comment=before.last_comment)
    if checked and not checked.code:
        return checked
    if load_ledger(context.github, context.project, pr) != before.findings:
        save_ledger(context.github, pr=pr, ledger=before.findings, project=context.project.id)
    note = "The plan challenge did not finish, so it recorded no findings."
    reasons = [line.text for line in checked.lines] if checked else []
    context.github.create_comment(pr, " ".join([note, *reasons]))
    return checked
