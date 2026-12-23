"""Whether a bug's triage asked the owner about a risk that was accepted earlier."""

from vidhi.core.commands import RUN_NEXT, is_command
from vidhi.core.github import Comment
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment

RISK_QUESTION = (
    "An approved spec or plan accepted this as a risk; the triage comment quotes the line. To have "
    f"it fixed anyway, write a comment that starts with `{RUN_NEXT.word}`, with anything the team "
    "should know below it. To leave it as it is, close the issue."
)


def risk_waiting(
    comments: list[Comment], *, project: str, trusted: frozenset[str], approvers: frozenset[str]
) -> bool:
    """Whether triage asked the owner about an accepted risk and no approver has answered."""
    asked = [
        comment.id
        for comment in comments
        if comment.author in trusted
        and read_markers(comment.body, kind="accepted-risk", project=project)
    ]
    answers = [
        comment.id
        for comment in comments
        if is_command(comment.body, RUN_NEXT.word) and is_approver_comment(comment, approvers)
    ]
    return max(asked, default=0) > max(answers, default=0)
