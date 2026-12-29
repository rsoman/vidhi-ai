"""The saved approvals of a plan: the comments that say which commit was approved."""

from dataclasses import dataclass

from vidhi.core.github import Comment
from vidhi.core.markers import read_markers


@dataclass(frozen=True)
class PlanRecord:
    """One saved approval: its comment, the approval's id, the commit and the plan files."""

    comment: Comment
    approval: int
    head: str
    files: tuple[str, ...]


def plan_records(
    comments: list[Comment], *, project: str, trusted: frozenset[str]
) -> list[PlanRecord]:
    """The saved approvals that name their commit, oldest first."""
    return [
        PlanRecord(
            comment,
            int(marker.fields["approval"]),
            str(marker.fields["head"]),
            tuple(path for path in str(marker.fields.get("files", "")).split(",") if path),
        )
        for comment in comments
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="plan-pin", project=project)
        if "head" in marker.fields
    ]


def answered_comments(
    comments: list[Comment], *, project: str, trusted: frozenset[str]
) -> set[int]:
    """The ids of the comments the harness has already replied to."""
    return {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="command", project=project)
    }
