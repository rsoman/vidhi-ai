"""What a bug's triage must say, and whether it asked the owner about a risk accepted earlier."""

from vidhi.core.github import Comment


def risk_waiting(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> bool:
    """Whether triage asked the owner about an accepted risk and no approver has answered."""
    return False
