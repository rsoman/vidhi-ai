"""What a review or QA round says about each finding that was raised before it."""

from pathlib import Path

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.ledger import Finding, LedgerError, save_ledger
from vidhi.core.outcome import Outcome
from vidhi.core.steps import PLAN_CHALLENGE
from vidhi.services.fix_loop import check_regression
from vidhi.services.owner_commands import (
    FindingMove,
    load_ledger,
    refused,
    require_owner,
    sync_disputed_label,
)

# The roles that judge the work of others; None is the owner on their computer.
REVIEWING_ROLES = frozenset({None, "lead-engineer", "qa"})


def check_finding(
    context: PrContext[GitHub],
    move: FindingMove,
    *,
    pr: int,
    repo: Path | None = None,
    role: str | None = None,
) -> Outcome:
    """Record that a finding is "fixed" or "not-fixed" now, and close a fixed one. A bug is closed
    only with the commit and a test that proves it."""
    github, project = context.github, context.project
    ledger = load_ledger(github, project, pr)
    try:
        if role not in REVIEWING_ROLES:
            raise LedgerError(f"A review or QA says whether a finding is fixed, not {role}")
        if move.status not in ("fixed", "not-fixed"):
            raise LedgerError(f"Say fixed or not-fixed, not {move.status}")
        finding = ledger.get(move.finding_id)
        if role is None:
            require_owner(github, "fixed", role=role, approvers=context.approvers)
        if finding.step == PLAN_CHALLENGE:
            raise LedgerError(f"{finding.id} is a plan finding: the plan challenge closes it")
        fixed = move.status == "fixed"
        if fixed and finding.bug:
            _prove_fix(context, finding, move, repo)
        ledger = ledger.check(move.finding_id, fixed=fixed, regression_checked=fixed)
    except LedgerError as error:
        return refused(f"Ledger unchanged: {error}")
    save_ledger(github, pr=pr, ledger=ledger, project=project.id)
    outcome = Outcome()
    sync_disputed_label(github, pr, ledger, outcome)
    return outcome


def _prove_fix(
    context: PrContext[GitHub], finding: Finding, move: FindingMove, repo: Path | None
) -> None:
    """Refuse to close a bug unless its test fails before the fix and passes after it."""
    if repo is None or move.fix_sha is None or move.test_path is None:
        raise LedgerError(
            f"{finding.id} is a bug: give --fix SHA and --test PATH, or say not-fixed"
        )
    result = check_regression(repo, context.project, fix_sha=move.fix_sha, test_path=move.test_path)
    if not result.passed:
        raise LedgerError(result.message)
