"""The walkthrough an approver asks for by comment, on its own beside the pipeline's work."""

from dataclasses import dataclass, field
from pathlib import Path

from vidhi.adapters.claude_cli import Claude
from vidhi.adapters.git import replace_folder_from
from vidhi.config.env import environment
from vidhi.core.commands import WALKTHROUGH
from vidhi.core.constants import AI_BUILT_LABEL, RUNNING_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import Comment, PipelineGitHub
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.team_message import working, your_turn
from vidhi.services.review import use_default_branch_settings
from vidhi.services.run_step import ClaudeRun, run_step
from vidhi.services.sign_in import run_sign_in
from vidhi.services.team_post import post_team

UNFINISHED = (
    f"The walkthrough did not finish. Comment `{WALKTHROUGH.word}` to try again. "
    "You can merge without it."
)
RUNNING = "The walkthrough starts when the running step has ended."
NOT_STARTED = "The walkthrough did not start:"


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
        post_team(context.github, number, your_turn(refusal))
        outcome = Outcome()
        outcome.say(refusal)
        return Asked(outcome)
    if context.github.labeled_issues(RUNNING_LABEL):
        post_team(context.github, number, working(RUNNING))
    return Asked(start=True)


def _refusal(
    context: PrContext[PipelineGitHub], number: int, *, author: str, enabled: bool, on_pr: bool
) -> str:
    """Why the walkthrough cannot start, or "" when it can."""
    comment = Comment(0, WALKTHROUGH.word, author)
    if not is_approver_comment(comment, context.approvers):
        return f"`{WALKTHROUGH.word}` was ignored: {not_approver_reason(comment)}."
    if not enabled:
        return (
            f"{NOT_STARTED} the pipeline on GitHub is switched off. "
            f"Run `harness-step walkthrough {number}` on your computer."
        )
    problem = run_sign_in(environment()).problem
    if problem:
        return f"{NOT_STARTED} {problem}"
    if not on_pr:
        return f"`{WALKTHROUGH.word}` works on a pull request, not on an issue."
    pull = context.github.pull_request(number)
    if pull.state != "open":
        return f"{NOT_STARTED} this pull request is closed."
    if AI_BUILT_LABEL not in pull.labels or pull.head_repo != pull.base_repo:
        return f"{NOT_STARTED} this pull request is not one the team built."
    return ""


def take_default_branch_settings(repo: Path, ref: str) -> None:
    """Replace the PR's settings, rules and workflows with the default branch's, so the PR cannot
    say what the run may do, and an older PR is not held to an older version."""
    use_default_branch_settings(repo, ref)
    replace_folder_from(repo, ref, ".github/workflows")


def report_blocked(context: PrContext[PipelineGitHub], pr: int, problems: list[str]) -> None:
    """Say on the PR why the walkthrough cannot run in this project."""
    post_team(context.github, pr, your_turn(f"{NOT_STARTED} {' '.join(problems)}"))


def run_walkthrough(context: PrContext[PipelineGitHub], pr: int, run: ClaudeRun[Claude]) -> Outcome:
    """Run the walkthrough step, and say so on the PR when it does not finish. It changes no
    label and starts no other step."""
    head = context.github.pull_request(pr).head_sha
    latest = max((c.id for c in context.github.comments(pr)), default=0)
    outcome = run_step("walkthrough", pr, context, run, commands=False)
    if not outcome.code:
        return outcome
    if not _posted(context, pr, after=latest, head=head):
        report_unfinished(context, pr)
    # Already answered on the PR, so the clean-up job must not say it did not finish.
    outcome.code = 0
    return outcome


def _posted(context: PrContext[PipelineGitHub], pr: int, *, after: int, head: str) -> bool:
    """Whether this run posted a walkthrough of the commit it started on. A push during the run
    moves the PR on, and the walkthrough still counts."""
    return any(
        marker.fields.get("head") == head
        for comment in context.github.comments(pr)
        if comment.id > after and comment.author in context.trusted
        for marker in read_markers(comment.body, kind="walkthrough", project=context.project.id)
    )


def report_unfinished(context: PrContext[PipelineGitHub], pr: int) -> None:
    """Say on the PR that the walkthrough did not finish."""
    post_team(context.github, pr, your_turn(UNFINISHED))
