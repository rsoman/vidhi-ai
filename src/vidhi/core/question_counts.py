"""Counts the questions asked before building, from hidden lines left on the issue."""

from collections.abc import Iterable

from vidhi.core.github import Comment
from vidhi.core.markers import read_markers

# The steps that ask questions before building.
QUESTION_STEPS = ("issue", "spec")


def question_counts(
    comments: Iterable[Comment], *, project: str, trusted: frozenset[str]
) -> dict[str, int]:
    """The number of questions each step asked. A step with no line is left out, because its count
    is unknown.
    """
    totals: dict[str, int] = {}
    for comment in comments:
        if comment.author not in trusted:
            continue
        for marker in read_markers(comment.body, kind="questions", project=project):
            step, count = marker.fields["step"], marker.fields["count"]
            if step in QUESTION_STEPS and isinstance(count, int) and count >= 0:
                totals[str(step)] = totals.get(str(step), 0) + count
    return totals
