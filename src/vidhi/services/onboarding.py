"""Describing an existing project on GitHub: one run answers one label or comment."""

from dataclasses import replace
from typing import Any

from vidhi.core.context import PrContext
from vidhi.core.github import InterviewGitHub
from vidhi.core.onboarding import Move, next_onboarding_move
from vidhi.core.outcome import Outcome
from vidhi.services.interview import StepRunner
from vidhi.services.run_step import ClaudeRun, run_step


def run_onboarding(
    context: PrContext[InterviewGitHub],
    issue: int,
    *,
    comment_id: int | None,
    run: ClaudeRun[Any],
    step_runner: StepRunner = run_step,
) -> Outcome:
    """Act on one event on an onboarding issue. comment_id names the comment, or
    None for a label.
    """
    github = context.github
    comment = github.comment(comment_id) if comment_id else None
    move = next_onboarding_move(
        github.issue(issue),
        comment,
        label_events=github.label_events(issue),
        approvers=context.approvers,
    )
    if move is Move.NOTHING:
        outcome = Outcome()
        outcome.say(f"Issue {issue}: this event starts nothing in the onboarding.")
        return outcome
    return step_runner("onboard", issue, context, replace(run, arguments=("--comments",)))
