"""What the harness needs to run the test guard again."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class WorkflowRun:
    """One GitHub Actions workflow run: its id, and whether it is queued, in_progress or
    completed (a run can be re-run only once it is completed)."""

    id: int
    status: str


class GuardRuns(Protocol):
    """Finds the test guard run for a commit and asks GitHub to run it again. This needs the
    workflow's own token, not the agent App's.
    """

    def latest_run(self, workflow: str, head_sha: str) -> WorkflowRun | None:
        """The newest run of this workflow file for this commit, or None when there is none."""
        ...

    def rerun(self, run_id: int) -> None:
        """Ask GitHub to run this workflow run again."""
        ...
