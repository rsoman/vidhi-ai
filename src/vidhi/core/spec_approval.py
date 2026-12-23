"""Which approvals of a spec count."""

from vidhi.core.github import Comment


def counting_approvals(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> list[Comment]:
    """The approvers' own spec approvals, without those the harness answered as posted too early."""
    return []
