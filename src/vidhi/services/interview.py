"""The issue interview on GitHub: one run answers one label or comment."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from vidhi.core.context import PrContext
from vidhi.core.github import InterviewGitHub
from vidhi.core.interview import CREATE, InterviewEvent, Move, is_short, next_interview_move
from vidhi.core.outcome import Outcome
from vidhi.services.run_step import ClaudeRun, run_step

# Runs one step on a number with a context and a ClaudeRun; run_step in real use, a fake in tests.
StepRunner = Callable[[str, int, Any, Any], Outcome]


def run_interview(
    context: PrContext[InterviewGitHub],
    issue: int,
    *,
    comment_id: int | None,
    run: ClaudeRun[Any],
    step_runner: StepRunner = run_step,
) -> Outcome:
    """Act on one event on an interview issue. comment_id names the comment, or None for a label."""
    github, project = context.github, context.project
    found = github.issue(issue)
    comments = github.comments(issue)
    event = InterviewEvent(github.comment(comment_id) if comment_id else None)
    move = next_interview_move(
        found,
        comments,
        event,
        label_events=github.label_events(issue),
        approvers=context.approvers,
        team=context.trusted - context.approvers,
        project=project.id,
    )
    outcome = Outcome()
    if move is Move.NOTHING:
        outcome.say(f"Issue {issue}: this event starts nothing in the interview.")
        return outcome
    if move is Move.TOO_EARLY and event.comment is not None:
        github.create_comment(
            issue,
            f"The draft comes first: answer the questions until the product owner shows the "
            f"decisions and the draft, then comment `{CREATE.word}`. Nothing was created.\n\n"
            f"<!-- harness-command v1 project={project.id} comment={event.comment.id} -->",
        )
        outcome.say(f"Issue {issue}: {CREATE.word} came before the draft; replied.")
        return outcome
    arguments = ["--comments"]
    if move is Move.CREATE:
        arguments.append("--create")
    elif is_short(found):
        arguments.append("--short")
    return step_runner("issue", issue, context, replace(run, arguments=tuple(arguments)))
