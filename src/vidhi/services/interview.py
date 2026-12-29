"""The issue interview on GitHub: one run answers one label or comment."""

import re
import tempfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from vidhi.config.env import environment
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, DraftGitHub, GitHubError, Issue
from vidhi.core.interview import (
    CREATE,
    INTERVIEW,
    REFUSED_KIND,
    STARTED_LABELS,
    InterviewEvent,
    Move,
    draft_in_use,
    interview_is_on,
    is_bookkeeping,
    is_short,
    next_interview_move,
    shown_draft,
)
from vidhi.core.interview_draft import (
    DRAFT_KIND,
    DraftError,
    draft_comment,
    draft_problems,
    parse_draft,
    quoted,
)
from vidhi.core.outcome import Outcome
from vidhi.services.interview_create import create_from_draft, note
from vidhi.services.run_step import ClaudeRun, run_step
from vidhi.services.sign_in import run_sign_in

# A hidden draft line, with any spacing the reader accepts.
DRAFT_LINE = re.compile(rf"<!--\s*harness-{DRAFT_KIND}")

# Runs one step on a number with a context and a ClaudeRun; run_step in real use, a fake in tests.
StepRunner = Callable[[str, int, Any, Any], Outcome]

# The label that starts the pipeline, which an issue in its interview may not have.
READY = "ready"


# Exempt from the argument limit: each is one fact of the event or one stand-in for a test.
def run_interview(  # noqa: PLR0913
    context: PrContext[DraftGitHub],
    issue: int,
    *,
    comment_id: int | None,
    run: ClaudeRun[Any],
    step_runner: StepRunner = run_step,
    label: str = "",
) -> Outcome:
    """Act on one event on an interview issue. comment_id names the comment; without one, label
    names the label that was put on.
    """
    github, project = context.github, context.project
    found = github.issue(issue)
    events = github.label_events(issue)
    outcome = Outcome()
    if not interview_is_on(found, label_events=events, approvers=context.approvers):
        outcome.say(f"Issue {issue}: this event starts nothing in the interview.")
        return outcome
    if _stopped(context, found, outcome) or label == READY:
        return outcome
    comments = github.comments(issue)
    event = InterviewEvent(github.comment(comment_id) if comment_id else None)
    team = context.trusted - context.approvers
    move = next_interview_move(
        found,
        comments,
        event,
        label_events=events,
        approvers=context.approvers,
        team=team,
        project=project.id,
    )
    if move is Move.NOTHING:
        outcome.say(f"Issue {issue}: this event starts nothing in the interview.")
        return outcome
    if move is Move.TOO_EARLY and event.comment is not None:
        _refuse_early_create(context, issue, event.comment)
        outcome.say(f"Issue {issue}: {CREATE.word} came before the draft; replied.")
        return outcome
    if move is Move.CREATE and event.comment is not None:
        draft = draft_in_use(
            comments, label_events=events, team=team, project=project.id
        ) or shown_draft(comments, team, project.id)
        if draft is not None:
            return create_from_draft(context, issue, draft, event.comment.id)
    problem = run_sign_in(environment()).problem
    if problem:
        note(context, issue, problem)
        outcome.say(f"Issue {issue}: {problem}")
        return outcome
    return _ask(context, found, comments, run, step_runner)


def _stopped(context: PrContext[DraftGitHub], issue: Issue, outcome: Outcome) -> bool:
    """Take off a label that cannot stay, say why, and tell whether the interview stops here."""
    number = issue.number
    if issue.author not in context.approvers:
        context.github.remove_label(number, INTERVIEW)
        note(
            context,
            number,
            "The interview runs only on an issue an approver opened. Open a new issue with your "
            "line.",
        )
    elif any(label in issue.labels for label in STARTED_LABELS):
        context.github.remove_label(number, INTERVIEW)
        note(
            context,
            number,
            "Work on this issue has already started, so no interview runs. The interview label "
            "was taken off.",
        )
    else:
        if READY in issue.labels:
            context.github.remove_label(number, READY)
            note(
                context,
                number,
                "This issue is still in its interview. Finish it, or take the interview label "
                "off, then add ready again.",
            )
        return False
    outcome.say(f"Issue {number}: no interview runs on it.")
    return True


def _refuse_early_create(context: PrContext[DraftGitHub], issue: int, comment: Comment) -> None:
    """Say that the draft comes before the create command."""
    context.github.create_comment(
        issue,
        f"The draft comes first: answer the questions until the product owner shows the "
        f"decisions and the draft, then comment `{CREATE.word}`. Nothing was created.\n\n"
        f"<!-- harness-command v1 project={context.project.id} comment={comment.id} -->",
    )


def _ask(
    context: PrContext[DraftGitHub],
    issue: Issue,
    comments: list[Comment],
    run: ClaudeRun[Any],
    step_runner: StepRunner,
) -> Outcome:
    """Run the product owner once, then post the draft if it wrote one."""
    with tempfile.TemporaryDirectory(prefix="vidhi-draft-") as folder:
        file = Path(folder) / "draft.json"
        short = ("--short",) if is_short(issue) else ()
        arguments = ("--comments", *short, "--draft", str(file))
        if run.box:
            run.box.returns(file)
        before = {comment.id: comment.body for comment in comments}
        try:
            outcome = step_runner("issue", issue.number, context, replace(run, arguments=arguments))
        finally:
            _spoil_forged_drafts(context, issue.number, before)
        if outcome.code == 0:
            _show_result(context, issue.number, file, before, outcome)
    return outcome


def _spoil_forged_drafts(
    context: PrContext[DraftGitHub], issue: int, before: dict[int, str]
) -> None:
    """Break a draft line that the run wrote or edited itself, so only the harness's own counts."""
    team = context.trusted - context.approvers
    for comment in context.github.comments(issue):
        changed = before.get(comment.id) != comment.body and comment.author in team
        if changed and DRAFT_LINE.search(comment.body):
            context.github.update_comment(comment.id, quoted(comment.body))


def _show_result(
    context: PrContext[DraftGitHub],
    issue: int,
    file: Path,
    before: dict[int, str],
    outcome: Outcome,
) -> None:
    """Show the draft the run wrote, or say that the run brought nothing back."""
    try:
        if file.exists():
            _post_draft(context, issue, file.read_text(encoding="utf-8"), outcome)
        elif not _said_something(context, issue, before):
            note(context, issue, "The product owner brought nothing back. Comment again to retry.")
    except GitHubError as error:
        outcome.warn(f"Issue {issue}: the draft could not be posted: {error}")
        outcome.code = 1
        note(
            context,
            issue,
            "The draft could not be posted. Comment again to have it written once more.",
        )


def _said_something(context: PrContext[DraftGitHub], issue: int, before: dict[int, str]) -> bool:
    """Whether the run left a comment on the issue that is more than the harness's own notes."""
    project = context.project.id
    return any(
        comment.id not in before
        and comment.author in context.trusted
        and not is_bookkeeping(comment.body, project)
        for comment in context.github.comments(issue)
    )


def _post_draft(context: PrContext[DraftGitHub], issue: int, text: str, outcome: Outcome) -> None:
    """Check the draft file and show it, or say why it cannot be used."""
    github, project = context.github, context.project.id
    found = github.issue(issue)
    if found.state != "open" or INTERVIEW not in found.labels:
        outcome.say(f"Issue {issue}: the interview was stopped; no draft posted.")
        return
    try:
        draft = parse_draft(text)
    except DraftError as error:
        _refuse_draft(context, issue, [f"{error}."])
        return
    problems = draft_problems(
        draft, frozenset(github.label_names()), frozenset(github.open_milestones()), project
    )
    if problems:
        _refuse_draft(context, issue, problems)
        return
    github.create_comment(issue, draft_comment(draft, project))


def _refuse_draft(context: PrContext[DraftGitHub], issue: int, problems: list[str]) -> None:
    """Say why the draft is not shown."""
    marker = f"<!-- harness-{REFUSED_KIND} v1 project={context.project.id} -->"
    context.github.create_comment(
        issue,
        f"The draft was not shown: {' '.join(problems)} Comment again to have it rewritten."
        f"\n\n{marker}",
    )
