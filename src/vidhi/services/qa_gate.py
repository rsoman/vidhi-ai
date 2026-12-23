"""QA waits until the lead engineer's review of the current code has nothing open."""

from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import CLOSED
from vidhi.core.reviewed import looked_at
from vidhi.core.run_record import read_run_records
from vidhi.services.owner_commands import load_ledger


def review_not_clean(context: PrContext[GitHub], pr: int, comments: list[Comment]) -> str | None:
    """Why QA may not start yet, or None."""
    project = context.project
    records = read_run_records(comments, project=project.id, trusted=context.trusted)
    if not looked_at(records, "review", context.github.pull_request(pr).head_sha):
        return (
            f"The lead engineer has not reviewed the current code on PR {pr}. Run the review step "
            "first."
        )
    findings = load_ledger(context.github, project, pr).findings
    open_ids = [f.id for f in findings if f.step == "review" and f.status not in CLOSED]
    if not open_ids:
        return None
    return (
        f"Review findings are still open on PR {pr}: {', '.join(open_ids)}. QA starts once each is "
        "closed."
    )
