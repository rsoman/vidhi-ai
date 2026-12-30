"""Answers the spec approvals that QA's first review overtook."""

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.spec_approval import counting_approvals, too_early
from vidhi.core.spec_pr import SPEC_REVIEW, open_findings
from vidhi.core.step_approval import step_runs
from vidhi.core.team_message import your_turn
from vidhi.services.owner_commands import load_ledger
from vidhi.services.team_post import post_team


def answer_early_approvals(context: PrContext[GitHub], *, pr: int) -> None:
    """When the first finished spec review leaves a finding open, answer each approval posted
    before it, once. An answered approval no longer counts."""
    project, trusted = context.project, context.trusted
    open_ids = open_findings(load_ledger(context.github, project, pr).findings)
    if not open_ids:
        return
    comments = context.github.comments(pr)
    runs = step_runs(comments, step=SPEC_REVIEW, project=project.id, trusted=trusted)
    finished = [comment.id for comment, outcome in runs if outcome == "ok"]
    # A later review does not take back an approval that the first one left standing.
    if len(finished) > 1:
        return
    first = finished[0] if finished else None
    for approval in counting_approvals(
        comments, project=project.id, trusted=trusted, approvers=context.approvers
    ):
        # Later approvals were given for a reviewed spec, so they stand.
        if first is None or approval.id < first:
            marker = f"<!-- harness-command v1 project={project.id} comment={approval.id} -->"
            post_team(context.github, pr, your_turn(f"{too_early(open_ids)}\n{marker}"))
