"""A step after the review waits until the checks before it saw the current code and have nothing
open."""

from vidhi.core.context import PrContext
from vidhi.core.github import Comment, GitHub
from vidhi.core.ledger import CLOSED
from vidhi.core.reviewed import looked_at
from vidhi.core.run_record import read_run_records
from vidhi.services.owner_commands import load_ledger

# How the messages name each check.
NAMES = {"review": "Review", "qa": "QA"}


def not_clean(
    context: PrContext[GitHub], pr: int, comments: list[Comment], steps: tuple[str, ...]
) -> str | None:
    """Why the next step may not start yet, or None when each of these checks is clean."""
    project = context.project
    records = read_run_records(comments, project=project.id, trusted=context.trusted)
    head = context.github.pull_request(pr).head_sha
    findings = load_ledger(context.github, project, pr).findings
    for step in steps:
        if not looked_at(records, step, head):
            return (
                f"{NAMES[step]} has not finished on the current code of PR {pr}. Run the {step} "
                "step first."
            )
        open_ids = [f.id for f in findings if f.step == step and f.status not in CLOSED]
        if open_ids:
            return (
                f"{NAMES[step]} findings are still open on PR {pr}: {', '.join(open_ids)}. The "
                "next step starts once each is closed."
            )
    return None
