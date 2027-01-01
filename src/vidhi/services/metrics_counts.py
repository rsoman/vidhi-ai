"""The blocking finding counts of each merged pull request, for the weekly file and the export."""

from vidhi.core.github import Comment
from vidhi.core.pr_record import PrRecord
from vidhi.core.review_counts import REVIEWS, ReviewCounts, count, findings_of, verdict
from vidhi.core.run_record import read_run_records

COUNT_COLUMNS = (*(column for _, column, _ in REVIEWS), "blocking_dismissed", "ticket_clean")


def pr_counts(pr: PrRecord, *, project: str, trusted: frozenset[str]) -> ReviewCounts | None:
    """The counts of one pull request, or None when its findings cannot be read."""
    comments: list[Comment] = [c for c in pr.comments if c.author in trusted]
    findings = findings_of(comments, project=project)
    if findings is None:
        return None
    return count(findings, read_run_records(comments, project=project, trusted=trusted))


def ticket_verdicts(
    prs: list[PrRecord], *, project: str, trusted: frozenset[str], partial: bool
) -> dict[int, str]:
    """Whether each pull request's ticket was clean, by pull request number. With only part of
    the history read, no ticket can be called clean."""
    tickets: dict[int, list[PrRecord]] = {}
    for pr in prs:
        tickets.setdefault(pr.issue_number or -pr.number, []).append(pr)
    verdicts: dict[int, str] = {}
    for members in tickets.values():
        parts = [pr_counts(pr, project=project, trusted=trusted) for pr in members]
        # Each merged change of code needs its own finished code review.
        code = [
            part
            for pr, part in zip(members, parts, strict=True)
            if pr.state == "merged" and _changes_code(pr)
        ]
        reviewed = bool(code) and all(part is not None and part.code_reviewed for part in code)
        found = "unknown" if partial else verdict(parts, reviewed=reviewed)
        verdicts.update({pr.number: found for pr in members})
    return verdicts


def _changes_code(pr: PrRecord) -> bool:
    """Whether the PR changes more than specs and documents. One with no known files counts."""
    return not pr.files or any(not path.startswith(("specs/", "docs/")) for path in pr.files)


def count_columns(counts: ReviewCounts | None, clean: str) -> dict[str, str]:
    """The weekly file's columns. A review that did not run, or an unreadable list, is empty."""
    columns = {"ticket_clean": clean}
    if counts is not None:
        columns["blocking_dismissed"] = str(counts.dismissed)
        columns.update(
            {
                column: str(counts.blocking[step])
                for step, column, _ in REVIEWS
                if step in counts.blocking
            }
        )
    return columns
