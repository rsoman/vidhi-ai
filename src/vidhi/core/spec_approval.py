"""Which approvals of a spec count, and the reply to one that came too early."""

from vidhi.core.commands import APPROVE_SPEC, is_command
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment


def counting_approvals(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> list[Comment]:
    """The approvers' own spec approvals, without those the harness answered as posted too early."""
    answered = {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="command", project=project)
    }
    return [
        comment
        for comment in comments
        if comment.id not in answered
        and is_command(comment.body, APPROVE_SPEC.word)
        and is_approver_comment(comment, approvers)
    ]


def too_early(open_ids: list[str]) -> str:
    """The reply to an approval that QA's review overtook with these findings open."""
    are, they = ("is", "it is") if len(open_ids) == 1 else ("are", "they are")
    return (
        f"Your approval came before QA's review finished, and {', '.join(open_ids)} {are} open. "
        f"Approve again with `{APPROVE_SPEC.word}` once {they} answered."
    )
