"""Where a plan stands: whether the lead engineer has read it, which of its findings are not closed,
and whether an approval counts.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from vidhi.core.github import Comment
from vidhi.core.ledger import Finding


@dataclass(frozen=True)
class PlanStanding:
    """What is known about the latest plan on a PR."""

    version: Comment | None = None
    # The latest approval written after the plan, its challenge and any ruling on its findings.
    approval: Comment | None = None
    ignored: tuple[str, ...] = ()
    challenged: bool = False
    unclosed: tuple[str, ...] = ()
    to_answer: tuple[str, ...] = ()

    @property
    def approved(self) -> bool:
        """Whether the plan was challenged, has no open finding and was then approved."""
        return False


# Exempt from the argument limit: each is a separate fact about the PR or who counts on it.
def plan_standing(  # noqa: PLR0913
    comments: list[Comment],
    findings: Iterable[Finding],
    *,
    head: str,
    project: str,
    trusted: frozenset[str],
    approvers: frozenset[str],
) -> PlanStanding:
    """Work out where the plan stands from the PR's comments, oldest first, and its findings."""
    return PlanStanding()
