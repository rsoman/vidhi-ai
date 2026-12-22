"""Describing an existing project on GitHub: the work behind `harness-pipeline onboard` (the
command is vidhi.cli.pipeline, run by the onboarding job of step.yml).

One run answers one event on an onboarding issue: the label being put on, or a comment. It reads
the issue afresh, asks vidhi.core.onboarding what the event starts, and either stops or runs the
onboard step through the step runner, which leaves its run record on the issue like every team
step.
"""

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
    """Act on one event on onboarding issue `issue`; comment_id names the comment, None the label.

    How:
    1. read the issue, its label changes and, for a comment event, the comment itself by its id,
       so who wrote it comes from GitHub and not from the workflow;
    2. decide the move (next_onboarding_move);
    3. nothing: say so and stop;
    4. run: run the onboard step on the issue as the product owner, telling the skill it runs by
       comments (`--comments`).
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
