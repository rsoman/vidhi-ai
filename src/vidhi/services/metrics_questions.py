"""The weekly metrics' count of questions asked before building."""

from vidhi.core.pr_record import PrRecord
from vidhi.core.question_counts import QUESTION_STEPS, question_counts

# One column per step that asks questions, in the weekly file.
QUESTION_COLUMNS = tuple(f"questions_{step}" for step in QUESTION_STEPS)


def question_columns(pr: PrRecord, *, project: str, trusted: frozenset[str]) -> dict[str, str]:
    """How many questions each step asked about the PR's issue; empty when not recorded."""
    counts = question_counts(pr.issue_comments, project=project, trusted=trusted)
    return {
        f"questions_{step}": str(counts[step]) if step in counts else "" for step in QUESTION_STEPS
    }
