"""Answers the spec approvals that QA's first review overtook."""

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.spec_approval import counting_approvals, too_early
from vidhi.core.spec_pr import SPEC_REVIEW, open_findings
from vidhi.core.step_approval import first_finished
from vidhi.services.owner_commands import load_ledger


def answer_early_approvals(context: PrContext[GitHub], *, pr: int) -> None:
    """After a finished spec review that leaves a finding open, answer each approval posted before
    the first review finished, once. An answered approval no longer counts."""
    project, trusted = context.project, context.trusted
    open_ids = open_findings(load_ledger(context.github, project, pr).findings)
    if not open_ids:
        return
    comments = context.github.comments(pr)
    first = first_finished(comments, step=SPEC_REVIEW, project=project.id, trusted=trusted)
    for approval in counting_approvals(
        comments, project=project.id, trusted=trusted, approvers=context.approvers
    ):
        # Later approvals were given for a reviewed spec, so they stand.
        if first is None or approval.id < first:
            marker = f"<!-- harness-command v1 project={project.id} comment={approval.id} -->"
            context.github.create_comment(pr, f"{too_early(open_ids)}\n{marker}")
