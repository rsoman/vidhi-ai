"""The run record of a step that stopped with no usage to count."""

from vidhi.core.claude_sign_in import Kind
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.run_record import Usage, format_record
from vidhi.core.steps import STEP_ROLES
from vidhi.services.ticket_totals import post_run_record


def post_record_without_plugin(  # noqa: PLR0913, PLR0917 (the facts of one short record)
    context: PrContext[GitHub],
    pr: int,
    step: str,
    round_number: int,
    ran_by: str,
    sign_in: Kind | None,
    log: Outcome,
    *,
    note: str = "",
) -> None:
    """Leave a failed run record for a step with no usage to count. With no note, it says the
    plugin did not load."""
    record = format_record(
        context.project,
        role=STEP_ROLES[step],
        step=step,
        round_number=round_number,
        harness="none",
        head="",
        usage=Usage(0, 0, 0, 0, 0, 0, 0.0),
        outcome="error",
        ran_by=ran_by,
        sign_in=sign_in,
    )
    summary, marker = record.split("\n", 1)
    note = note or "The harness's plugin did not load, so the team did not run."
    post_run_record(context, pr, f"{summary} {note}\n{marker}", log)
