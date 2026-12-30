"""What every gate may look at."""

from dataclasses import dataclass

from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub


@dataclass(frozen=True)
class GateInput:
    """What every check may look at: the step, its PR and its comments."""

    step: str
    context: PrContext[GitHub]
    pr: int
    comments: list[Comment]
    round_number: int = 1
    # The PR's latest commit when the step started, "" for a step on an issue.
    head: str = ""
