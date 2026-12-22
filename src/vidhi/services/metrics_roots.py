"""The weekly metrics' count of findings per root step."""

from vidhi.core.ledger import Ledger
from vidhi.core.root_steps import ROOT_STEPS

# One column per root step, in the weekly file.
ROOT_COLUMNS = tuple(f"findings_root_{step}" for step in ROOT_STEPS)


def root_counts(ledger: Ledger) -> dict[str, str]:
    """How many findings of the PR have each root step, leaving out the dismissed ones."""
    counts: dict[str, int] = dict.fromkeys(ROOT_STEPS, 0)
    for finding in ledger.findings:
        if finding.status != "dismissed":
            counts[finding.root_step] += 1
    return {f"findings_root_{step}": str(counts[step]) for step in ROOT_STEPS}
