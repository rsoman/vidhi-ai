"""How many blocking findings each review raised, for one pull request or a whole ticket."""

from dataclasses import dataclass

from vidhi.core.github import Comment
from vidhi.core.ledger import Finding, Ledger, LedgerError
from vidhi.core.markers import Marker
from vidhi.core.steps import PLAN_CHALLENGE

# Each review step, in the order it happens: its step, its weekly file column and its words.
REVIEWS = (
    ("spec-review", "blocking_spec_review", "spec review"),
    (PLAN_CHALLENGE, "blocking_plan_challenge", "plan challenge"),
    ("review-tests", "blocking_test_review", "test review"),
    ("bug-check", "blocking_bug_check", "bug check"),
    ("review", "blocking_code_review", "code review"),
    ("qa", "blocking_qa", "QA"),
)
# The review that every merged code change needs before its ticket can be called clean.
CODE_REVIEW = "review"
NOT_KNOWN = "Blocking findings: not known."


@dataclass(frozen=True)
class ReviewCounts:
    """The blocking findings of each review that ran, and how many the owner dismissed."""

    blocking: dict[str, int]
    dismissed: int
    # Whether a code review ran to its end.
    code_reviewed: bool


def findings_of(comments: list[Comment], *, project: str) -> tuple[Finding, ...] | None:
    """The findings in these trusted comments, none without a list, or None when the list
    cannot be read."""
    try:
        for comment in comments:
            ledger = Ledger.from_comment(comment.body, project=project)
            if ledger is not None:
                return ledger.findings
    except LedgerError:
        return None
    return ()


def count(findings: tuple[Finding, ...], records: list[Marker]) -> ReviewCounts:
    """Count per review. A review ran when it has a finished run or raised a finding. A dismissed
    finding is left out, unless it was accepted as a risk."""
    finished = {str(r.fields["step"]) for r in records if r.fields.get("outcome") == "ok"}
    ran = finished | {finding.step for finding in findings}
    blocking = {step: 0 for step, _, _ in REVIEWS if step in ran}
    dismissed = 0
    for finding in findings:
        if not finding.blocking or finding.step not in blocking:
            continue
        if finding.status == "dismissed" and not finding.is_accepted_risk:
            dismissed += 1
        else:
            blocking[finding.step] += 1
    return ReviewCounts(blocking, dismissed, CODE_REVIEW in finished)


def sentence(counts: ReviewCounts) -> str:
    """The counts in words, empty when no review ran."""
    if not counts.blocking:
        return ""
    listed = ", ".join(
        f"{words} {counts.blocking[step]}" for step, _, words in REVIEWS if step in counts.blocking
    )
    dismissed = f" Dismissed: {counts.dismissed}." if counts.dismissed else ""
    return f"Blocking findings: {listed}.{dismissed}"


def verdict(parts: list[ReviewCounts | None], *, reviewed: bool) -> str:
    """Whether a ticket was clean, from the counts of all its pull requests: "unknown" when one
    cannot be read or its code was not all reviewed, else "no" when any finding counted, else
    "yes"."""
    known = [part for part in parts if part is not None]
    if len(known) != len(parts) or not reviewed:
        return "unknown"
    return "no" if any(any(part.blocking.values()) for part in known) else "yes"
