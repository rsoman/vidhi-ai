"""Owner commands: the human gates only an approver may pass (spec 002 AC12, AC24; spec 001 AC13).

Stub for the red commit of port 7 row 1.
"""

from vidhi.github import Comment


def is_approver_comment(comment: Comment, approvers: frozenset[str]) -> bool:
    """Not built yet (red)."""
    raise NotImplementedError
