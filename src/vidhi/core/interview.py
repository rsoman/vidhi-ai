"""What each label or comment on an interview issue starts."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from vidhi.core.commands import CREATE
from vidhi.core.github import Comment, Issue, LabelEvent
from vidhi.core.markers import MARKER, PAIR, read_markers
from vidhi.core.owner import is_approver_comment, labeled_by

# The label that starts the interview on an issue.
INTERVIEW = "interview"

# The first word of the issue's body that asks for the short Q&A instead of the deep interview.
SHORT_MARKER = "--short"

# The hidden marker the product owner puts on its draft comment, so the code can tell that the
# draft was shown. Only markers from the team's own accounts count.
DRAFT_KIND = "interview-draft"

# The marker kinds of the harness's own bookkeeping comments on an issue: a run record after every
# run, and the reply to an approver command. Neither is part of the conversation, so they are
# skipped when looking for the last thing the product owner said.
BOOKKEEPING_KINDS = ("run", "command")

__all__ = ["CREATE", "DRAFT_KIND", "INTERVIEW", "SHORT_MARKER"]


class Move(Enum):
    """What an event on an interview issue starts: nothing, a question or draft, creating the issue,
    or a note that the draft comes first.
    """

    NOTHING = "nothing"
    ASK = "ask"
    CREATE = "create"
    TOO_EARLY = "too-early"


@dataclass(frozen=True)
class InterviewEvent:
    """The event that started this run: a comment, or None for the label being put on."""

    comment: Comment | None = None


def draft_marker(project: str) -> str:
    """The hidden marker the product owner writes at the end of its draft comment."""
    return f"<!-- harness-{DRAFT_KIND} v1 project={project} -->"


def is_short(issue: Issue) -> bool:
    """Whether the issue's body starts with the short marker, asking for the short Q&A."""
    words = issue.body.split(maxsplit=1)
    return bool(words) and words[0] == SHORT_MARKER


def next_interview_move(  # noqa: PLR0913 (each argument is one fact the rule needs)
    issue: Issue,
    comments: list[Comment],
    event: InterviewEvent,
    *,
    label_events: Iterable[LabelEvent],
    approvers: frozenset[str],
    team: frozenset[str],
    project: str,
) -> Move:
    """What this event starts. Only an approver's label and comments count, and /create works only
    just after a draft.
    """
    if issue.state != "open" or INTERVIEW not in issue.labels:
        return Move.NOTHING
    if labeled_by(label_events, INTERVIEW) not in approvers:
        return Move.NOTHING
    if event.comment is None:
        return Move.ASK
    if not is_approver_comment(event.comment, approvers):
        return Move.NOTHING
    first_line = event.comment.body.strip().splitlines()[:1]
    if first_line and first_line[0].strip() == CREATE.word:
        return Move.CREATE if _draft_shown(comments, team, project) else Move.TOO_EARLY
    return Move.ASK


def _draft_shown(comments: list[Comment], team: frozenset[str], project: str) -> bool:
    """Whether the last thing the team said is the draft, so that an old draft is never turned into
    an issue.
    """
    for comment in reversed(comments):
        if comment.author not in team:
            continue
        if _is_bookkeeping(comment.body, project):
            continue
        return bool(read_markers(comment.body, kind=DRAFT_KIND, project=project))
    return False


def _is_bookkeeping(body: str, project: str) -> bool:
    """Whether the comment is a run record or a reply to a command, not something the team said."""
    for match in MARKER.finditer(body):
        pairs = dict(PAIR.findall(match.group(2)))
        if match.group(1) in BOOKKEEPING_KINDS and pairs.get("project") == project:
            return True
    return False
