"""Marks a finding as about security, posts the risk list and accepts the listed risks."""

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome


def mark_security(context: PrContext[GitHub], pr: int, finding_id: str, *, role: str) -> Outcome:
    """Mark a plan finding as about security."""
    raise NotImplementedError
