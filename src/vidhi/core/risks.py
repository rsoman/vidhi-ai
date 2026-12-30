"""The text rules of a proposed risk: the harm line, the plan's list and the risk list comment."""

from collections.abc import Iterable

from vidhi.core.ledger import Finding

MAX_HARM = 150


def plan_risk_problems(plan_text: str, findings: Iterable[Finding]) -> list[str]:
    """What is wrong with the plan's list of risks."""
    raise NotImplementedError
