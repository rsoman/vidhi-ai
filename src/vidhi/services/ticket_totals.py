"""Keeps the totals line of a ticket up to date each time a run record is posted."""

from vidhi.config.wiring import app_context
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome


def post_run_record(context: PrContext[GitHub], number: int, record: str, log: Outcome) -> None:
    """Post a run record on an issue or PR, then update the ticket's totals line."""
    raise NotImplementedError(app_context.__name__)


def update_totals(
    context: PrContext[GitHub], number: int, writer: PrContext[GitHub], log: Outcome
) -> None:
    """Read every run record of the ticket and write its totals line in each place."""
    raise NotImplementedError
