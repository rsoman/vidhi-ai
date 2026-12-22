"""One pull request as the metrics and the export see it, and the protocol of where PRs come from.

Why in the core layer: the GitHub reader (an adapter) builds these records and the metrics and
export services read them, so the type must sit below both.
"""

from dataclasses import dataclass
from typing import Protocol

from vidhi.core.github import Comment


@dataclass(frozen=True)
class PrRecord:
    """Everything the metrics need about one PR, read once from GitHub."""

    number: int
    title: str
    state: str  # open, merged or closed
    labels: tuple[str, ...]
    created_at: str
    merged_at: str | None
    additions: int
    deletions: int
    comments: tuple[Comment, ...]
    commit_dates: tuple[str, ...]  # oldest first
    first_commit_checks: tuple[str | None, ...]  # conclusions; None while a check still runs
    spec_text: str | None
    # The issue the PR says it closes, and that issue's comments (the questions asked before
    # building are counted there).
    issue_number: int | None = None
    issue_comments: tuple[Comment, ...] = ()


class MetricsSource(Protocol):
    """Where the PRs come from: GitHubMetricsSource in real use, a fake in tests."""

    def metric_prs(self) -> list[PrRecord]:
        """Every PR of the repository, open, closed and merged, with what the metrics need."""
        ...

    def escaped_defect_bodies(self) -> list[str]:
        """The bodies of issues labelled escaped-defect ("Defect from #<n>")."""
        ...
