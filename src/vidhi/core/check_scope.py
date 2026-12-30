"""Decides whether the review and QA after a fix may look at the fix only, and words the notice."""

from dataclasses import dataclass

from vidhi.core.ledger import Ledger
from vidhi.core.markers import Marker


@dataclass(frozen=True)
class Scope:
    """How big the next review or QA is. line is what its report starts with, empty when nothing
    needs saying."""

    small: bool
    line: str
    start: str
    end: str
    answered: tuple[str, ...]


def answered_by(ledger: Ledger) -> tuple[str, ...]:
    """The ids of the findings a fix run is asked to answer."""
    raise NotImplementedError


def fix_fields(step: str, ledger: Ledger) -> tuple[str, ...]:
    """The extra fields a fix run's record holds: the findings it was asked to answer."""
    raise NotImplementedError


def scope_of(step: str, records: list[Marker], ledger: Ledger, head: str) -> Scope:
    """The size of the check this step is about to make, from the run records and the findings."""
    raise NotImplementedError


def scope_notice(step: str, scope: Scope) -> str:
    """The words added to the prompt of a review or QA, empty when there is nothing to add."""
    raise NotImplementedError
