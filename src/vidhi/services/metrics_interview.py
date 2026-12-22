"""The weekly metrics' count of the interview in the terminal, whose record is on the issue that
a PR closes rather than on the PR.
"""

from collections.abc import Iterable

from vidhi.core.markers import Marker
from vidhi.core.pr_record import PrRecord
from vidhi.core.run_record import read_run_records


def interview_records(pr: PrRecord, *, project: str, trusted: frozenset[str]) -> list[Marker]:
    """The interview records of the issue a merged PR closed, leaving out those that only point
    to another issue's numbers."""
    if pr.state != "merged":
        return []
    records = read_run_records(list(pr.issue_comments), project=project, trusted=trusted)
    return [r for r in records if is_terminal_interview(r) and "usage_on" not in r.fields]


def is_terminal_interview(record: Marker) -> bool:
    """Whether a record is of an interview on the owner's computer."""
    return record.fields["step"] == "issue" and "ran_on" not in record.fields


def repeated_closers(prs: Iterable[PrRecord]) -> set[int]:
    """The merged PRs that close an issue an earlier one in the list already closed."""
    closed: set[int] = set()
    repeats: set[int] = set()
    for pr in prs:
        if pr.state != "merged" or pr.issue_number is None:
            continue
        if pr.issue_number in closed:
            repeats.add(pr.number)
        closed.add(pr.issue_number)
    return repeats
