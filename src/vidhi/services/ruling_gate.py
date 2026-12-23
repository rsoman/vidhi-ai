"""The engineer waits while the owner still has to rule on a finding."""

from vidhi.core.commands import DISMISS, UPHOLD
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.services.owner_commands import load_ledger


def open_question(context: PrContext[GitHub], pr: int) -> str | None:
    """Why triage and the fix step wait while the reviewer asks the owner to decide something."""
    findings = load_ledger(context.github, context.project, pr).findings
    asked = [finding.id for finding in findings if finding.asks_owner]
    if not asked:
        return None
    return (
        f"Only the owner can decide {', '.join(asked)} on PR {pr}. An approver comments "
        f"{DISMISS.word} <id> to let the change stand or {UPHOLD.word} <id> to have it undone."
    )


def open_dispute(context: PrContext[GitHub], pr: int) -> str | None:
    """Why the fix step waits while any finding is disputed."""
    disputed = load_ledger(context.github, context.project, pr).disputed_ids()
    if not disputed:
        return None
    return (
        f"Disputes still open on PR {pr}: {', '.join(disputed)}. The fix round waits until "
        "an approver rules on each (/uphold <id> or /dismiss <id>), so every upheld "
        "finding is fixed in one round."
    )
