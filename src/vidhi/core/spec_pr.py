"""Which PRs change only specs, and which spec review findings still block."""

from collections.abc import Iterable, Sequence

from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.ledger import CLOSED, Finding
from vidhi.core.markers import Marker

# The folders a spec PR may change: the specs and the product pages.
SPEC_FOLDERS = ("specs/", "docs/product/")
# The step that reviews a spec PR, and the one that reviews any other PR.
SPEC_REVIEW = "spec-review"
CODE_REVIEW = "review"
# The step in which the product owner answers the spec review, and how often it may answer one
# review before the owner decides.
SPEC_ANSWER = "spec-answer"
MAX_SPEC_ANSWERS = 2


def is_spec_pr(files: Iterable[str]) -> bool:
    """Whether the PR adds or changes a spec and changes nothing but specs and product pages."""
    paths = list(files)
    return any(SPEC_FILE.match(path) for path in paths) and all(
        path.startswith(SPEC_FOLDERS) for path in paths
    )


def review_step(files: Sequence[str]) -> str:
    """The review step for a PR that changes these files: QA's spec review or the code review."""
    return SPEC_REVIEW if is_spec_pr(files) else CODE_REVIEW


def open_findings(findings: Iterable[Finding]) -> list[str]:
    """The ids of the spec review's findings that are not closed yet, blocking or not."""
    return [f.id for f in findings if f.step == SPEC_REVIEW and f.status not in CLOSED]


def open_blocking_findings(findings: Iterable[Finding]) -> list[str]:
    """The ids of the spec review's blocking findings that are not closed yet, in ledger order."""
    return [
        finding.id
        for finding in findings
        if finding.step == SPEC_REVIEW and finding.blocking and finding.status not in CLOSED
    ]


def spec_answers(records: list[Marker]) -> int:
    """How often the product owner answered the latest spec review."""
    steps = [str(r.fields["step"]) for r in records if r.fields["outcome"] == "ok"]
    if SPEC_REVIEW in steps:
        steps = steps[len(steps) - steps[::-1].index(SPEC_REVIEW) :]
    return steps.count(SPEC_ANSWER)


def given_up(findings: Iterable[Finding], records: list[Marker]) -> frozenset[str]:
    """The spec findings the product owner could not close in all its tries."""
    if spec_answers(records) < MAX_SPEC_ANSWERS:
        return frozenset()
    return frozenset(open_findings(findings))
