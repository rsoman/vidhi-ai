"""The questions a step asked before building, counted per issue.

The issue step and the spec step each leave a hidden line on the issue with how many questions they
asked: `<!-- harness-questions v1 project=<id> step=issue|spec count=<n> -->`. All the lines of
one step on one issue add up to one round. A step with no line has no known count.
"""

import re
from collections.abc import Iterable

from vidhi.core.github import Comment
from vidhi.core.markers import read_markers

# The steps that ask questions before building.
QUESTION_STEPS = ("issue", "spec")

# "Closes #5", "fixes #5" or "Resolved #5" in a PR description.
CLOSING_WORDS = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)", re.IGNORECASE)


def issue_named(description: str) -> int | None:
    """The first issue a PR description says it closes, or None."""
    match = CLOSING_WORDS.search(description)
    return int(match.group(1)) if match else None


def question_counts(
    comments: Iterable[Comment], *, project: str, trusted: frozenset[str]
) -> dict[str, int]:
    """The questions each step asked, from the issue's comments.

    Only steps with a count are in the answer, so a missing step stays unknown. Only this
    project's lines from trusted accounts count, and a count that is not a whole number of zero or
    more is skipped.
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
