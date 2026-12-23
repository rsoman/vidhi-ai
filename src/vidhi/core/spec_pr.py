"""Which PRs change only specs, and which spec review findings still block."""

from collections.abc import Iterable, Sequence

from vidhi.core.ac_coverage import SPEC_FILE
from vidhi.core.ledger import CLOSED, Finding
from vidhi.core.markers import Marker
from vidhi.core.steps import PLAN_CHALLENGE

# The folders a spec PR may change: the specs and the product pages.
SPEC_FOLDERS = ("specs/", "docs/product/")
# The step that reviews a spec PR, and the one that reviews any other PR.
SPEC_REVIEW = "spec-review"
CODE_REVIEW = "review"
# The step in which the product owner answers the spec review, and how often it may answer one
# review before the owner decides.
SPEC_ANSWER = "spec-answer"
MAX_SPEC_ANSWERS = 2
# The steps that work on a spec, so a criterion may still change around them.
SPEC_STEPS = frozenset({SPEC_REVIEW, SPEC_ANSWER})
# How many reviews in a row may only check answers to small findings before one counts again.
MAX_FREE_ROUNDS = 3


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
    """The findings the owner may dismiss without a dispute: spec findings the product owner could
    not close in all its tries, and plan findings still open once the tests were written."""
    findings = list(findings)
    left: list[str] = []
    if any(r.fields["step"] == "tests" and r.fields["outcome"] == "ok" for r in records):
        left = [f.id for f in findings if f.step == PLAN_CHALLENGE and f.status not in CLOSED]
    if spec_answers(records) >= MAX_SPEC_ANSWERS:
        left += open_findings(findings)
    return frozenset(left)


def counted_reviews(findings: Iterable[Finding], records: list[Marker]) -> int:
    """How many finished spec reviews count towards the limit. One after a review that found nothing
    blocking only checks small answers, so it is free, but not for ever."""
    blocked = {f.round for f in findings if f.step == SPEC_REVIEW and f.blocking}
    rounds = [
        r.fields.get("round")
        for r in records
        if r.fields["step"] == SPEC_REVIEW and r.fields["outcome"] == "ok"
    ]
    counted, free = 0, 0
    for before in [None, *rounds][: len(rounds)]:
        only_small = before is not None and before not in blocked
        if only_small and free < MAX_FREE_ROUNDS:
            free += 1
        else:
            counted, free = counted + 1, 0
    return counted
