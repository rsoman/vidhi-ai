"""After a step that finished: checks that its result is on GitHub, and says what is missing."""

from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.core.ledger import Ledger, save_ledger
from vidhi.core.outcome import Outcome
from vidhi.core.step_result import (
    ISSUE_RESULT_STEPS,
    REVIEW_KINDS,
    WALKTHROUGH_REFUSED,
    WORK_ON,
    Left,
    earlier_branch,
    what_is_missing,
    without_added,
)
from vidhi.core.team_message import your_turn
from vidhi.services.claude_run import Box
from vidhi.services.gates import GateInput
from vidhi.services.owner_commands import load_ledger
from vidhi.services.plan_challenge import Before
from vidhi.services.team_post import post_team


@dataclass(frozen=True)
class Ended:
    """How Claude's run ended: whether it finished, and the team's last message, safe to show."""

    finished: bool
    last_message: str = ""


def continue_earlier_work(gate: GateInput, box: Box | None) -> None:
    """Have a retry in the container start on the branch an earlier run of the issue left."""
    if box and gate.step in ISSUE_RESULT_STEPS:
        notes = [c.body for c in gate.comments if c.author in gate.context.trusted]
        box.continues(earlier_branch(notes, gate.step, gate.pr))


def before_result(gate: GateInput, repo: Path | None) -> Before:
    """What to compare with after the step: the latest comment, the findings and the branch."""
    comments = gate.context.github.comments(gate.pr)
    return Before(
        findings=_findings(gate),
        last_comment=max((c.id for c in comments), default=0),
        branch=current_branch(repo) if repo and gate.step in ISSUE_RESULT_STEPS else "",
    )


def check_result(
    gate: GateInput, repo: Path | None, before: Before, ended: Ended
) -> Outcome | None:
    """Check the step left its result. When it did not, take back the findings it added and say
    what is missing. None when the result is there."""
    github, project = gate.context.github, gate.context.project
    left = _what_it_left(gate, before)
    missing = what_is_missing(gate.step, gate.pr, left, project=project.id)
    if not missing:
        return None
    kept = without_added(before.findings, left.after)
    if kept != left.after:
        save_ledger(github, pr=gate.pr, ledger=kept, project=project.id)
    branch = _pushed_branch(repo, before) if repo and gate.step in ISSUE_RESULT_STEPS else ""
    if branch:
        missing += " " + WORK_ON.format(branch=branch)
    # The owner asked for the walkthrough on the PR, so the reason it does not count goes there.
    if missing.startswith(WALKTHROUGH_REFUSED):
        post_team(gate.context.github, gate.pr, your_turn(missing))
    outcome = Outcome(code=1)
    outcome.warn(missing)
    outcome.warn(ended.last_message)
    return outcome


def _what_it_left(gate: GateInput, before: Before) -> Left:
    """Read from GitHub what this run left."""
    context = gate.context
    comments = tuple(
        comment.body
        for comment in context.github.comments(gate.pr)
        if comment.id > before.last_comment and comment.author in context.trusted
    )
    after = _findings(gate)
    if gate.step not in ISSUE_RESULT_STEPS:
        head = context.github.pull_request(gate.pr).head_sha
        return Left(comments, before.findings, after, head=head)
    # A fork's PR is never the team's.
    has_pr = any(
        pr.state == "open" and pr.head_repo == pr.base_repo
        for pr in context.github.pulls_closing(gate.pr)
    )
    return Left(comments, before.findings, after, has_pr=has_pr)


def _findings(gate: GateInput) -> Ledger:
    """The PR's findings for a review; none for the other steps, which add none."""
    if gate.step not in REVIEW_KINDS:
        return Ledger()
    return load_ledger(gate.context.github, gate.context.project, gate.pr)


def current_branch(repo: Path) -> str:
    """The branch that is checked out, or "" when there is none."""
    return run_git(repo, "branch", "--show-current").strip()


def _pushed_branch(repo: Path, before: Before) -> str:
    """The branch the team moved to and pushed, or ""."""
    branch = current_branch(repo)
    if not branch or branch == before.branch:
        return ""
    pushed = f"refs/remotes/origin/{branch}"
    found = run_git(repo, "for-each-ref", "--format=%(refname)", pushed).splitlines()
    return branch if pushed in found else ""
