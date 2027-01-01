"""What each label or comment on a project description issue starts."""

from collections.abc import Iterable
from enum import Enum

from vidhi.core.commands import ADD_RULE, is_command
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
    """What this event starts. Only an approver's label and comments start a run."""
    if issue.state != "open" or ONBOARDING not in issue.labels:
        return Move.NOTHING
    if labeled_by(label_events, ONBOARDING) not in approvers:
        return Move.NOTHING
    if comment is not None and is_command(comment.body, ADD_RULE.word):
        # A command to the harness, not an answer.
        return Move.NOTHING
    if comment is None or is_approver_comment(comment, approvers):
        return Move.RUN
    return Move.NOTHING
