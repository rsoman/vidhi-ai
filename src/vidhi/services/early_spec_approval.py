"""Answers the spec approvals that QA's review overtook."""

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.spec_approval import counting_approvals, too_early
from vidhi.core.spec_pr import open_findings
from vidhi.services.owner_commands import load_ledger


def answer_early_approvals(context: PrContext[GitHub], *, pr: int) -> None:
    """After a finished spec review that leaves a finding open, answer each approval posted before
    now, once. An answered approval no longer counts."""
    project = context.project
    open_ids = open_findings(load_ledger(context.github, project, pr).findings)
    if not open_ids:
        return
    for approval in counting_approvals(
        context.github.comments(pr),
        project=project.id,
        trusted=context.trusted,
        approvers=context.approvers,
    ):
        marker = f"<!-- harness-command v1 project={project.id} comment={approval.id} -->"
        context.github.create_comment(pr, f"{too_early(open_ids)}\n{marker}")
