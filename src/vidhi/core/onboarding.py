"""Describing an existing project on GitHub: the label, and what each event on the issue starts.

Why a module of its own, at the bottom layer: the rule "what does this comment or label start"
holds no input or output, so it is a pure function tested on plain data, and the workflow's
service only reads GitHub, calls it and acts on the answer.

The step runs on an issue that carries the `onboarding` label: an approver puts the label on, and
answers the gaps in comments.
"""

from collections.abc import Iterable
from enum import Enum

from vidhi.core.github import Comment, Issue, LabelEvent
from vidhi.core.owner import is_approver_comment, labeled_by

# The label that starts the step on an issue.
ONBOARDING = "onboarding"


class Move(Enum):
    """What an event on an onboarding issue starts: nothing, or one run of the onboard step."""

    NOTHING = "nothing"
    RUN = "run"


def next_onboarding_move(
    issue: Issue,
    comment: Comment | None,
    *,
    label_events: Iterable[LabelEvent],
    approvers: frozenset[str],
) -> Move:
    """What this event starts; comment is the new comment, or None when the label was put on.

    How, in order:
    1. a closed issue, or one without the label, starts nothing;
    2. the label must have last been put on by an approver, or nothing starts, comments included;
    3. the label being put on starts a run;
    4. a comment starts a run only when an approver wrote it themselves (not another login, the
       team, or a comment signed by Claude).
    """
    if issue.state != "open" or ONBOARDING not in issue.labels:
        return Move.NOTHING
    if labeled_by(label_events, ONBOARDING) not in approvers:
        return Move.NOTHING
    if comment is None or is_approver_comment(comment, approvers):
        return Move.RUN
    return Move.NOTHING
