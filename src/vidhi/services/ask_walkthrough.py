"""The walkthrough an approver asks for by comment, on its own beside the pipeline's work."""

from dataclasses import dataclass, field

from vidhi.adapters.claude_cli import Claude
from vidhi.core.commands import WALKTHROUGH
from vidhi.core.constants import AI_BUILT_LABEL, RUNNING_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, PipelineGitHub
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.services.pipeline_plan import SETTINGS_FOLDERS
from vidhi.services.run_step import ClaudeRun, run_step

UNFINISHED = (
    f"The walkthrough did not finish. Comment `{WALKTHROUGH.word}` to try again. "
    "You can merge without it."
)
RUNNING = "The walkthrough starts when the running step has ended."
OFF = "The walkthrough did not start: the pipeline on GitHub is switched off."


@dataclass(frozen=True)
class Asked:
    """What to say in the log, and whether the walkthrough step starts."""

    outcome: Outcome = field(default_factory=Outcome)
    start: bool = False


def ask_walkthrough(
    context: PrContext[PipelineGitHub],
    number: int,
    *,
    author: str,
    enabled: bool,
    on_pr: bool = True,
) -> Asked:
    """Decide whether an approver's comment starts a walkthrough, and reply when it does not or
    has to wait."""
    refusal = _refusal(context, number, author=author, enabled=enabled, on_pr=on_pr)
    if refusal:
        context.github.create_comment(number, refusal)
        outcome = Outcome()
        outcome.say(refusal)
        return Asked(outcome)
    if context.github.labeled_issues(RUNNING_LABEL):
        context.github.create_comment(number, RUNNING)
    return Asked(start=True)


def _refusal(
    context: PrContext[PipelineGitHub], number: int, *, author: str, enabled: bool, on_pr: bool
) -> str:
    """Why the walkthrough cannot start, or "" when it can."""
    comment = Comment(0, WALKTHROUGH.word, author)
    if not is_approver_comment(comment, context.approvers):
        return f"`{WALKTHROUGH.word}` was ignored: {not_approver_reason(comment)}."
    if not enabled:
        return OFF
    if not on_pr:
        return f"`{WALKTHROUGH.word}` works on a pull request, not on an issue."
    pull = context.github.pull_request(number)
    if pull.state != "open":
        return "The walkthrough did not start: this pull request is closed."
    if AI_BUILT_LABEL not in pull.labels or pull.head_repo != pull.base_repo:
        return "The walkthrough did not start: this pull request is not one the team built."
    # It runs in the PR's own checkout, so the PR may not set what the run is allowed to do.
    if any(p.startswith(SETTINGS_FOLDERS) for p in context.github.changed_files(number)):
        return (
            "The walkthrough did not start: this pull request changes .harness/ or .claude/, so "
            "the team does not work on it."
        )
    return ""


def run_walkthrough(context: PrContext[PipelineGitHub], pr: int, run: ClaudeRun[Claude]) -> Outcome:
    """Run the walkthrough step, and say so on the PR when it does not finish. It changes no
    label and starts no other step."""
    outcome = run_step("walkthrough", pr, context, run, commands=False)
    if not outcome.code:
        return outcome
    report_unfinished(context, pr)
    # Already said on the PR, so the clean-up job must not say it again.
    outcome.code = 0
    return outcome


def report_unfinished(context: PrContext[PipelineGitHub], pr: int) -> None:
    """Say on the PR that the walkthrough did not finish."""
    context.github.create_comment(pr, UNFINISHED)
