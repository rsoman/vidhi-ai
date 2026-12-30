"""Works out the notice a review or QA gets about the size of its check, and what a fix records."""

from vidhi.core.check_scope import REPORTS, fix_fields, scope_notice, scope_of
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.run_record import read_run_records
from vidhi.services.ledger_load import load_ledger


def notice_for(
    context: PrContext[GitHub], pr: int, step: str, comments: list[Comment], head: str
) -> str:
    """The notice for this step on this PR, empty for any step but review and QA."""
    if step not in REPORTS:
        return ""
    records = read_run_records(comments, project=context.project.id, trusted=context.trusted)
    ledger = load_ledger(context.github, context.project, pr)
    return scope_notice(step, scope_of(step, records, ledger, head))


def record_fields(context: PrContext[GitHub], pr: int, step: str) -> tuple[str, ...]:
    """The extra fields a step's run record holds: the findings a fix is asked to answer."""
    if step != "fix":
        return ()
    return fix_fields(step, load_ledger(context.github, context.project, pr))
