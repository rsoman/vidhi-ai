"""What the same-issue interview changes outside the interview itself: the pipeline does not queue
an issue still in its interview, and the weekly metrics count an interview run on GitHub.
"""

import pytest

from tests.fakes import BOT
from vidhi.core.github import Comment
from vidhi.core.pr_record import PrRecord
from vidhi.services.metrics_interview import interview_records, is_interview


def _record(extra: str) -> Comment:
    """A run record of an interview run, as a whole comment."""
    marker = (
        f"<!-- harness-run v1 project=example role=product-owner step=issue round=1 {extra} -->"
    )
    return Comment(1, f"Run record: interview.\n{marker}", BOT)


@pytest.mark.spec059_AC10
def test_an_interview_on_github_is_counted_with_no_run_time() -> None:
    pr = PrRecord(
        number=1,
        title="t",
        state="merged",
        labels=(),
        created_at="2026-12-01T00:00:00Z",
        merged_at="2026-12-02T00:00:00Z",
        additions=1,
        deletions=0,
        comments=(),
        commit_dates=(),
        first_commit_checks=(),
        spec_text=None,
        issue_number=7,
        issue_comments=(_record("outcome=ok ran_on=github duration_s=40 est_usd=0.5"),),
    )
    records = interview_records(pr, project="example", trusted=frozenset({BOT}))
    assert len(records) == 1 and is_interview(records[0])
