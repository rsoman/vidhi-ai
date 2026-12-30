"""Works out the notice a review or QA gets about the size of its check."""

from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub


def notice_for(
    context: PrContext[GitHub], pr: int, step: str, comments: list[Comment], head: str
) -> str:
    """The notice for this step on this PR, empty for any step but review and QA."""
    raise NotImplementedError
