"""Spec PRs: which PRs only change specs, and which spec-review findings still block.

A spec PR is reviewed by QA instead of the lead engineer, and its approval waits for QA's blocking
findings. This module only reads the file names and findings it is given.
"""

from collections.abc import Iterable, Sequence

from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.ledger import CLOSED, Finding

# The folders a spec PR may change: the specs and the product pages.
SPEC_FOLDERS = ("specs/", "docs/product/")
# The step that reviews a spec PR, and the one that reviews any other PR.
SPEC_REVIEW = "spec-review"
CODE_REVIEW = "review"


def is_spec_pr(files: Iterable[str]) -> bool:
    """Whether the PR adds or changes a spec and changes nothing but specs and product pages."""
    paths = list(files)
    return any(SPEC_FILE.match(path) for path in paths) and all(
        path.startswith(SPEC_FOLDERS) for path in paths
    )


def review_step(files: Sequence[str]) -> str:
    """The review step for a PR that changes these files: QA's spec review or the code review."""
    return SPEC_REVIEW if is_spec_pr(files) else CODE_REVIEW


def open_blocking_findings(findings: Iterable[Finding]) -> list[str]:
    """The ids of the spec review's blocking findings that are not closed yet, in ledger order."""
    return [
        finding.id
        for finding in findings
        if finding.step == SPEC_REVIEW and finding.blocking and finding.status not in CLOSED
    ]
