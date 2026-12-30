"""Checks a plan run that stopped to ask choices: there is no plan to check yet, only what it was
allowed to change.
"""

from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.services.part_plan import files_of_a_drop
from vidhi.services.plan_refusal import PLANS_FOLDER
from vidhi.services.plan_work import changed_criteria


def check_asking(context: PrContext[GitHub], pr: int, repo: Path, *, before: str) -> Outcome:
    """Check the run changed only what it may, and no criterion."""
    outcome = Outcome()
    allowed = (PLANS_FOLDER, *files_of_a_drop(context, pr))
    for path in run_git(repo, "diff", "--name-only", before).splitlines():
        if not path.startswith(allowed):
            outcome.warn(f"The plan step may only change plans, but it changed {path}.")
    for number in sorted(changed_criteria(repo, before)):
        outcome.warn(f"AC{number} may not change while a choice is still open.")
    outcome.code = 1 if outcome.lines else 0
    return outcome
