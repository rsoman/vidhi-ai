"""What the harness knows about GitHub: its data types and the protocols a GitHub client meets.

Why in the core layer: rules such as "is this comment an approver's" and "read the run records"
work on comments and pull requests, but must not depend on how they were fetched. The real client
(vidhi.adapters.github_rest) and the test fakes both meet these protocols.
"""

from dataclasses import dataclass
from typing import Protocol


class GitHubError(Exception):
    """GitHub refused or failed a request.

    status is the HTTP status when GitHub answered (401, 403, 404...), None when it could not be
    reached. The review on GitHub reads it to tell a refused token from other failures.
    """

    def __init__(self, message: str, *, status: int | None = None) -> None:
        """Keep the message for people and the status for code."""
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Comment:
    """One PR or issue comment: its id, text, the login that posted it, and when (ISO 8601, ""
    when unknown; the metrics count commits after the first review by it)."""

    id: int
    body: str
    author: str
    created_at: str = ""


@dataclass(frozen=True)
class PullRequest:
    """The parts of a PR the harness reads: its number, head commit, label names, the base commit
    (the red check compares the PR's tests with it) and whether it is still a draft (the ready check
    marks it ready; the review on GitHub skips drafts).

    The review on GitHub also reads whether it is open or merged, and which repositories its head
    and base branches live in: a head in another repository is a fork's PR. head_repo is "" when the
    fork was deleted.
    """

    number: int
    head_sha: str
    labels: tuple[str, ...]
    base_sha: str = ""
    state: str = "open"
    merged: bool = False
    draft: bool = False
    head_repo: str = ""
    base_repo: str = ""
    # The head branch's name, so the pipeline can check it out and push to it.
    head_ref: str = ""


@dataclass(frozen=True)
class Issue:
    """An issue: its number, label names, open or closed, and what the readers of it need beyond
    that. The pipeline reads the first three; the architecture review also reads the title, the
    body, who opened it and when (ISO 8601 UTC). A deleted author shows as the empty login."""

    number: int
    labels: tuple[str, ...]
    state: str = "open"
    title: str = ""
    body: str = ""
    author: str = ""
    created_at: str = ""


@dataclass(frozen=True)
class LabelEvent:
    """One label added ("labeled") or taken off ("unlabeled") a PR, and the login that did it.

    Why: the review on GitHub puts back label changes its own agent made during the run, and only
    those.
    """

    action: str
    label: str
    actor: str


class GitHub(Protocol):
    """What the harness needs from GitHub. GitHubClient in real use, a fake in tests."""

    def comments(self, pr: int) -> list[Comment]:
        """Every comment on the PR, oldest first."""
        ...

    def list_comments(self, pr: int) -> list[tuple[int, str]]:
        """(id, body) of every comment, the shape the ledger's CommentStore needs."""
        ...

    def create_comment(self, pr: int, body: str) -> int:
        """Post a comment and return its id."""
        ...

    def update_comment(self, comment_id: int, body: str) -> None:
        """Replace the text of one comment."""
        ...

    def add_labels(self, pr: int, labels: list[str]) -> None:
        """Add labels to the PR, keeping the ones it has."""
        ...

    def remove_label(self, pr: int, label: str) -> None:
        """Take one label off the PR; a label it does not carry is not an error."""
        ...

    def mark_ready(self, pr: int) -> None:
        """Mark a draft PR ready for review."""
        ...

    def create_status(self, sha: str, *, state: str, context: str, description: str) -> None:
        """Set a commit status (for example harness/walkthrough) on one commit."""
        ...

    def pull_request(self, pr: int) -> PullRequest:
        """The PR's head commit and labels."""
        ...

    def viewer_login(self) -> str:
        """The login the token signs in as (GET /user)."""
        ...

    def label_events(self, pr: int) -> list[LabelEvent]:
        """Every label added to or taken off the PR, oldest first, with who did it."""
        ...


class ReviewGitHub(GitHub, Protocol):
    """What the review on GitHub needs beyond GitHub: removing a comment (a ledger a review that did
    not finish created)."""

    def delete_comment(self, comment_id: int) -> None:
        """Delete one comment."""
        ...


class IssueReader(GitHub, Protocol):
    """What the pipeline and the architecture review both read: issues, one or by label."""

    def issue(self, number: int) -> Issue:
        """One issue with its labels, state, title, body and author."""
        ...

    def labeled_issues(self, label: str, state: str = "open") -> list[Issue]:
        """The issues (not PRs) with the label, newest first; state is open, closed or all."""
        ...


class PipelineGitHub(IssueReader, Protocol):
    """What the pipeline needs beyond reading issues: the PRs that close a feature and dispatch."""

    def pulls_closing(self, issue: int) -> list[PullRequest]:
        """Every PR, open or closed, whose description says it closes the issue."""
        ...

    def issue_closed_by(self, pr: int) -> int | None:
        """The issue the PR's description says it closes, or None."""
        ...

    def changed_files(self, pr: int) -> list[str]:
        """The paths the PR changes."""
        ...


@dataclass(frozen=True)
class WorkflowRun:
    """One GitHub Actions workflow run: its id, and whether it is queued, in_progress or
    completed (a run can be re-run only once it is completed)."""

    id: int
    status: str


class GuardRuns(Protocol):
    """Finding the project's test guard run for a commit and asking GitHub to run it again.

    Kept apart from GitHub because it needs the workflow's own token, which may re-run a workflow;
    the agent App's token may not.
    """

    def latest_run(self, workflow: str, head_sha: str) -> WorkflowRun | None:
        """The newest run of this workflow file for this commit, or None when there is none."""
        ...

    def rerun(self, run_id: int) -> None:
        """Ask GitHub to run this workflow run again."""
        ...


class CommentReader(GitHub, Protocol):
    """GitHub plus reading one comment by its id."""

    def comment(self, comment_id: int) -> Comment:
        """The comment with this id, with its author."""
        ...


class InterviewGitHub(IssueReader, CommentReader, Protocol):
    """What the issue interview on GitHub needs: the issue, its comments and label changes, and
    one comment by its id."""


@dataclass(frozen=True)
class MergedPull:
    """A merged PR's number and merge time (ISO 8601 UTC), which the reminder counts and orders."""

    number: int
    merged_at: str


class ArchitectureGitHub(IssueReader, ReviewGitHub, Protocol):
    """What the architecture review needs beyond the shared reads: writing issues, merged PRs and
    releases."""

    def create_issue(self, title: str, body: str, labels: list[str]) -> int:
        """Open an issue and return its number."""
        ...

    def update_issue(self, number: int, *, body: str | None = None, close: bool = False) -> None:
        """Replace an issue's body, and close it (as not planned) when close is set."""
        ...

    def merged_pulls_since(self, since: str) -> list[MergedPull]:
        """The PRs merged after this time ("" means all of them)."""
        ...

    def latest_release_time(self) -> str | None:
        """When the latest published release went out, or None when there is none."""
        ...
