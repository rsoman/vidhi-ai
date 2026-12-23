"""The create command of the interview on GitHub: the shown draft is written onto the interview
issue, with no Claude run. Every part is skipped when an earlier try already did it.
"""

from vidhi.core.context import PrContext
from vidhi.core.github import Comment, DraftGitHub, GitHubError, Issue
from vidhi.core.interview import CREATE, DONE_KIND, INTERVIEW, NOTE_KIND
from vidhi.core.interview_draft import (
    KINDS,
    ORIGINAL_KIND,
    Draft,
    draft_problems,
    original_comments,
    read_draft,
)
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome

# The last comment on an interview issue that now holds the requirement.
UPDATED = "This issue now holds the full requirement. Add the ready label to start the work."


def note(context: PrContext[DraftGitHub], number: int, text: str, about: int = 0) -> None:
    """Say something on the issue as the harness, naming the comment it is about."""
    named = f" comment={about}" if about else ""
    marker = f"<!-- harness-{NOTE_KIND} v1 project={context.project.id}{named} -->"
    context.github.create_comment(number, f"{text}\n\n{marker}")


def not_finished(what: str) -> str:
    """The message for a create command that did not finish."""
    return f"Not finished: {what}. Comment {CREATE.word} to try again."


def create_from_draft(
    context: PrContext[DraftGitHub], number: int, shown: Comment, command: int
) -> Outcome:
    """Write the shown draft onto the issue, then take the interview label off."""
    outcome = Outcome()
    draft = read_draft(shown.body, context.project.id)
    if draft is None:
        note(context, number, "The draft comes first: nothing can be read from the last one.")
        outcome.say(f"Issue {number}: the draft could not be read.")
        return outcome
    doing = "reading the repository's labels and milestones"
    try:
        milestones = context.github.open_milestones()
        problems = draft_problems(
            draft,
            frozenset(context.github.label_names()),
            frozenset(milestones),
            context.project.id,
        )
        if problems:
            note(context, number, not_finished(" ".join(problems).rstrip(".")), command)
            outcome.code = 1
            return outcome
        issue = context.github.issue(number)
        doing = "keeping the first title and body"
        _keep_original(context, issue, shown.id)
        doing = "opening the other issues"
        others = _open_others(context, number, shown.id, draft, milestones)
        doing = "changing the title and body"
        first = draft.issues[0]
        context.github.edit_issue(
            number,
            title=first.title,
            body=first.body,
            milestone=milestones.get(first.milestone),
        )
        doing = "changing the labels"
        _set_labels(context, issue, first.labels)
        doing = "writing the last comment"
        _say_done(context, number, shown.id, draft, others)
        doing = "taking the interview label off"
        context.github.remove_label(number, INTERVIEW)
    except GitHubError as error:
        note(context, number, not_finished(f"{doing} failed"), command)
        outcome.warn(f"Issue {number}: {doing} failed: {error}")
        outcome.code = 1
        return outcome
    outcome.say(f"Issue {number} now holds the draft.")
    return outcome


def _team(context: PrContext[DraftGitHub]) -> frozenset[str]:
    """The team's own accounts."""
    return context.trusted - context.approvers


def _marked(context: PrContext[DraftGitHub], number: int, kind: str, draft_id: int) -> list[str]:
    """The team's comments on the issue that hold this kind of marker for this draft."""
    return [
        comment.body
        for comment in context.github.comments(number)
        if comment.author in _team(context)
        for marker in read_markers(comment.body, kind=kind, project=context.project.id)
        if marker.fields.get("draft") == str(draft_id)
    ]


def _keep_original(context: PrContext[DraftGitHub], issue: Issue, draft_id: int) -> None:
    """Post the title and body the issue has now, unless an earlier try did."""
    parts = original_comments(issue.title, issue.body, context.project.id, draft_id=draft_id)
    kept = _marked(context, issue.number, ORIGINAL_KIND, draft_id)
    # Once every part is there the issue may already be changed, so nothing more is copied.
    if kept and len(kept) >= int(_field(kept[0], context.project.id, "of")):
        return
    for part in parts[len(kept) :]:
        context.github.create_comment(issue.number, part)


def _field(body: str, project: str, name: str) -> str:
    """One field of the copy's hidden line."""
    return str(read_markers(body, kind=ORIGINAL_KIND, project=project)[-1].fields[name])


def _open_others(
    context: PrContext[DraftGitHub],
    number: int,
    draft_id: int,
    draft: Draft,
    milestones: dict[str, int],
) -> list[int]:
    """Open an issue for each further requirement, finding those an earlier try opened."""
    opened: list[int] = []
    existing = (
        [issue for login in _team(context) for issue in context.github.issues_by(login)]
        if len(draft.issues) > 1
        else []
    )
    for place, wanted in enumerate(draft.issues[1:], start=2):
        marker = (
            f"<!-- harness-interview-split v1 project={context.project.id} from={number} "
            f"draft={draft_id} n={place} -->"
        )
        found = [issue.number for issue in existing if marker in issue.body]
        opened.append(
            found[0]
            if found
            else context.github.create_issue(
                wanted.title,
                f"{wanted.body}\n\n{marker}",
                list(wanted.labels),
                milestones.get(wanted.milestone),
            )
        )
    return opened


def _set_labels(context: PrContext[DraftGitHub], issue: Issue, wanted: tuple[str, ...]) -> None:
    """Add the draft's labels and take off the other one of feature and bug."""
    missing = [label for label in wanted if label not in issue.labels]
    if missing:
        context.github.add_labels(issue.number, missing)
    for label in KINDS:
        if label in issue.labels and label not in wanted:
            context.github.remove_label(issue.number, label)


def _say_done(
    context: PrContext[DraftGitHub],
    number: int,
    draft_id: int,
    draft: Draft,
    others: list[int],
) -> None:
    """The last comment, which also records how many questions were asked, once."""
    if _marked(context, number, DONE_KIND, draft_id):
        return
    project = context.project.id
    lines = [UPDATED]
    if others:
        lines.append(f"New issues: {', '.join(f'#{other}' for other in others)}.")
    lines.append(
        f"<!-- harness-questions v1 project={project} step=issue count={draft.questions} -->\n"
        f"<!-- harness-{DONE_KIND} v1 project={project} draft={draft_id} -->"
    )
    context.github.create_comment(number, "\n\n".join(lines))
