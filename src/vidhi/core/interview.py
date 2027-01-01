"""What each label or comment on an interview issue starts."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

from vidhi.core.commands import ADD_RULE, CREATE, is_command
from vidhi.core.constants import PIPELINE_LABEL, QUEUED_LABEL, RUNNING_LABEL
from vidhi.core.github import Comment, Issue, LabelEvent
from vidhi.core.interview_draft import DRAFT_KIND, ORIGINAL_KIND
from vidhi.core.markers import MARKER, PAIR, read_markers
from vidhi.core.owner import is_approver_comment, labeled_by

# The label that starts the interview on an issue.
INTERVIEW = "interview"

# The first word of the issue's body that asks for the short Q&A instead of the deep interview.
SHORT_MARKER = "--short"

# The hidden marker kinds of what the harness says about an interview, and of a finished one.
NOTE_KIND = "interview-note"
# A new draft that could not be shown. It is not bookkeeping, so it ends the draft before it.
REFUSED_KIND = "interview-refused"
DONE_KIND = "interview-done"

# The marker kinds of the harness's own bookkeeping comments on an issue: a run record after every
# run, the status comment, the reply to an approver command, and what the create command posts.
# None is part of the conversation, so they are skipped when looking for the last thing the product
# owner said.
BOOKKEEPING_KINDS = ("run", "status", "command", ORIGINAL_KIND, NOTE_KIND, DONE_KIND)

# The labels that say work on an issue has started.
STARTED_LABELS = (PIPELINE_LABEL, QUEUED_LABEL, RUNNING_LABEL)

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
    """The hidden marker that says a comment is a draft."""
    return f"<!-- harness-{DRAFT_KIND} v1 project={project} -->"


def is_create(comment: Comment) -> bool:
    """Whether the comment's first line is the create command."""
    first_line = comment.body.strip().splitlines()[:1]
    return bool(first_line) and first_line[0].strip() == CREATE.word


def interview_is_on(
    issue: Issue, *, label_events: Iterable[LabelEvent], approvers: frozenset[str]
) -> bool:
    """Whether the issue is open with the interview label, put on by an approver."""
    return (
        issue.state == "open"
        and INTERVIEW in issue.labels
        and labeled_by(label_events, INTERVIEW) in approvers
    )


def _labelled_at(label_events: Iterable[LabelEvent]) -> str:
    """When the interview label was last put on, "" when unknown."""
    times = [e.created_at for e in label_events if e.action == "labeled" and e.label == INTERVIEW]
    return times[-1] if times else ""


def draft_in_use(
    comments: list[Comment],
    *,
    label_events: Iterable[LabelEvent],
    team: frozenset[str],
    project: str,
) -> Comment | None:
    """The draft a create has already started to use, or None. Only a create started in this
    interview, that is since the label was last put on, counts.
    """
    since = _labelled_at(label_events)
    drafts = {
        c.id: c
        for c in comments
        if c.author in team and read_markers(c.body, kind=DRAFT_KIND, project=project)
    }
    for comment in reversed(comments):
        if comment.author not in team or (since and comment.created_at <= since):
            continue
        for marker in read_markers(comment.body, kind=ORIGINAL_KIND, project=project):
            found = drafts.get(int(marker.fields.get("draft", "0")))
            if found:
                return found
    return None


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
    events = list(label_events)
    if not interview_is_on(issue, label_events=events, approvers=approvers):
        return Move.NOTHING
    if event.comment is not None and is_command(event.comment.body, ADD_RULE.word):
        # A command to the harness, not an answer.
        return Move.NOTHING
    if event.comment is not None and not is_approver_comment(event.comment, approvers):
        return Move.NOTHING
    if draft_in_use(comments, label_events=events, team=team, project=project):
        # A create that is under way is finished before anything else is said.
        return Move.CREATE if event.comment and is_create(event.comment) else Move.NOTHING
    if event.comment is None:
        return Move.ASK
    if not is_create(event.comment):
        return Move.ASK
    draft = shown_draft(comments, team, project)
    if draft is None or not _in_order(_labelled_at(events), draft, event.comment):
        return Move.TOO_EARLY
    return Move.CREATE


def _in_order(labelled: str, draft: Comment, command: Comment) -> bool:
    """Whether the draft was shown in this interview, before the command was written."""
    if not draft.created_at:
        return True
    after_label = not labelled or draft.created_at > labelled
    return after_label and (not command.created_at or command.created_at >= draft.created_at)


def shown_draft(comments: list[Comment], team: frozenset[str], project: str) -> Comment | None:
    """The draft, when it is the last thing the team said, so that an old draft is never used."""
    for comment in reversed(comments):
        if comment.author not in team or is_bookkeeping(comment.body, project):
            continue
        return comment if read_markers(comment.body, kind=DRAFT_KIND, project=project) else None
    return None


def is_bookkeeping(body: str, project: str) -> bool:
    """Whether the comment is a run record, the status comment or something the harness said about
    the interview, not something the product owner said.
    """
    if read_markers(body, kind=DRAFT_KIND, project=project):
        return False
    for match in MARKER.finditer(body):
        pairs = dict(PAIR.findall(match.group(2)))
        if match.group(1) in BOOKKEEPING_KINDS and pairs.get("project") == project:
            return True
    return False
