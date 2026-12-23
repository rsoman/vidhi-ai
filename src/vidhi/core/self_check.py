"""What the engineer's self-check has to say, and what one leaves out."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Gaps:
    """What a self-check leaves out: the findings it does not cover, and what to tell the team."""

    uncovered: tuple[str, ...] = ()
    message: str = ""


def self_check_gaps(texts: Sequence[str], fixed: Sequence[str]) -> Gaps:
    """What is missing in the most complete self-check among these comments."""
    return Gaps()
