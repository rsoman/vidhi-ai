"""The issue interview on GitHub: its names, and what each event on an interview issue starts.

Why a module of its own, at the bottom layer: the rule "what does this comment or label start"
holds no input or output, so it is a pure function tested on plain data, and the workflow's
service only reads GitHub, calls it and acts on the answer.

The interview runs on an issue that carries the `interview` label: the product owner asks one
question per comment, an approver answers in comments, and the approver's `/create` after the
draft creates the new issue.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from vidhi.core.commands import CREATE
from vidhi.core.github import Comment, Issue, LabelEvent
from vidhi.core.markers import MARKER, PAIR, read_markers
from vidhi.core.owner import is_approver_comment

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
    """What an event on an interview issue starts.

    NOTHING: no run and no comment. ASK: a product-owner run that comments the opening, the next
    question or the draft (the product owner decides which). CREATE: a product-owner run that
    creates the issue from the draft and closes the interview issue. TOO_EARLY: a comment saying the
    draft comes first, and no run.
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
    """What this event starts on the interview issue.

    comments are the issue's comments, oldest first; label_events its label changes, oldest first.
    team are the accounts whose draft markers count (the agent App, GitHub Actions).

    How, in order:
    1. a closed issue, or one without the interview label, starts nothing;
    2. the label must have last been put on by an approver, or nothing starts, comments included;
    3. the label being put on starts the first question;
    4. a comment that is not an approver's own (another login, the team, or one signed by Claude)
       starts nothing;
    5. an approver's create command creates only when the draft is the product owner's latest
       word (_draft_shown); otherwise it is too early;
    6. any other approver comment starts the next question or the draft.
    """
    if issue.state != "open" or INTERVIEW not in issue.labels:
        return Move.NOTHING
    if _labeled_by(label_events) not in approvers:
        return Move.NOTHING
    if event.comment is None:
        return Move.ASK
    if not is_approver_comment(event.comment, approvers):
        return Move.NOTHING
    first_line = event.comment.body.strip().splitlines()[:1]
    if first_line and first_line[0].strip() == CREATE.word:
        return Move.CREATE if _draft_shown(comments, team, project) else Move.TOO_EARLY
    return Move.ASK


def _labeled_by(label_events: Iterable[LabelEvent]) -> str:
    """The login that last put the interview label on, or "" when no one did."""
    actor = ""
    for event in label_events:
        if event.action == "labeled" and event.label == INTERVIEW:
            actor = event.actor
    return actor


def _draft_shown(comments: list[Comment], team: frozenset[str], project: str) -> bool:
    """Whether the team's latest conversational comment is the product owner's draft.

    Why the latest, not any: after a draft the owner can ask for changes and the product owner can
    ask again; a create then would use a draft that is out of date.

    How: walk the comments from the newest, skip everyone but the team and the team's bookkeeping
    (run records, command replies), and look for the draft marker on the first one left.
    """
    for comment in reversed(comments):
        if comment.author not in team:
            continue
        if _is_bookkeeping(comment.body, project):
            continue
        return bool(read_markers(comment.body, kind=DRAFT_KIND, project=project))
    return False


def _is_bookkeeping(body: str, project: str) -> bool:
    """Whether the comment holds a run record or a command reply of this project.

    Why by kind alone, not by every field: an old or partly written record is still bookkeeping,
    never the product owner's words.
    """
    for match in MARKER.finditer(body):
        pairs = dict(PAIR.findall(match.group(2)))
        if match.group(1) in BOOKKEEPING_KINDS and pairs.get("project") == project:
            return True
    return False
