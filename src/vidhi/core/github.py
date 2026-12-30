"""The GitHub data the harness uses, and what a GitHub client must be able to do. The real client
and the test fakes both follow it.
"""

from dataclasses import dataclass
from typing import Any, Protocol


class GitHubError(Exception):
    """GitHub refused or failed a request. status is GitHub's error number, or None if it could not
    be reached.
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
    """The parts of a PR the harness reads. head_repo is "" when a forked copy was deleted."""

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
    # The base branch's name, and whether GitHub can merge the PR: None while it works this out.
    base_ref: str = ""
    mergeable: bool | None = None


@dataclass(frozen=True)
class Issue:
    """An issue and the parts of it the harness reads. A deleted author has an empty login."""

    number: int
    labels: tuple[str, ...]
    state: str = "open"
    title: str = ""
    body: str = ""
    author: str = ""
    created_at: str = ""


@dataclass(frozen=True)
class LabelEvent:
    """A label added to or removed from a PR, and who did it."""

    action: str
    label: str
    actor: str
    # When it happened (ISO 8601), "" when unknown.
    created_at: str = ""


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

    def changed_files(self, pr: int) -> list[str]:
        """The paths the PR changes."""
        ...

    def merge_base(self, base: str, head: str) -> str:
        """The commit where the branch at head left the branch at base."""
        ...

    def file_text(self, path: str, ref: str) -> str | None:
        """A file's text at one commit, or None when it is not there."""
        ...

    def folder_files(self, folder: str, ref: str) -> list[str]:
        """The paths of the files in a folder at one commit."""
        ...

    def commit_files(self, branch: str, parent: str, files: dict[str, str], message: str) -> str:
        """Add one commit with these files to a branch that is still at parent, and return it."""
        ...

    def issue_closed_by(self, pr: int) -> int | None:
        """The issue the PR belongs to: the lowest one it closes, or None."""
        ...

    def issues_closed(self, pr: int) -> tuple[int, ...]:
        """Every issue the PR closes, lowest first."""
        ...

    def pulls_closing(self, issue: int) -> list[PullRequest]:
        """Every PR, open or closed, with a closing line for the issue."""
        ...

    def create_issue(self, title: str, body: str, labels: list[str]) -> int:
        """Open an issue and return its number."""
        ...

    def labeled_issues(self, label: str, state: str = "open") -> list[Issue]:
        """The issues (not PRs) with the label, newest first; state is open, closed or all."""
        ...


class ReviewGitHub(GitHub, Protocol):
    """What the review on GitHub needs beyond GitHub: removing a comment (a ledger a review that did
    not finish created)."""

    def delete_comment(self, comment_id: int) -> None:
        """Delete one comment."""
        ...


class IssueReader(GitHub, Protocol):
    """What the pipeline and the architecture review both read: one issue with its details."""

    def issue(self, number: int) -> Issue:
        """One issue with its labels, state, title, body and author."""
        ...


class PipelineGitHub(IssueReader, Protocol):
    """What the pipeline needs: the issues, and the PRs that close them."""


class MergeReader(PipelineGitHub, Protocol):
    """What showing a merged ticket as done needs: the merged PRs of a commit."""

    def merged_pulls(self, sha: str) -> list[int]:
        """The numbers of the merged PRs that a commit of the default branch came from."""
        ...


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


class CommentReader(GitHub, Protocol):
    """GitHub plus reading one comment by its id."""

    def comment(self, comment_id: int) -> Comment:
        """The comment with this id, with its author."""
        ...


class TeamGitHub(CommentReader, Protocol):
    """What the team's GitHub commands need: reading anything, and opening a pull request."""

    @property
    def repository(self) -> str:
        """The repository, as "owner/name"."""
        ...

    def get(self, path: str, params: dict[str, str] | None = None) -> Any:
        """One GET request's JSON answer."""
        ...

    def pages(self, path: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
        """Every item of a list, page by page."""
        ...

    def diff(self, path: str) -> str:
        """The changes of a pull request or commit as text."""
        ...

    def create_pull(self, title: str, body: str, head: str, base: str) -> int:
        """Open a draft pull request and return its number."""
        ...

    def edit_pull(self, number: int, body: str) -> None:
        """Replace a pull request's description."""
        ...

    def create_review_comment(self, number: int, path: str, line: int, body: str) -> None:
        """Comment on one line of a pull request."""
        ...

    def default_branch(self) -> str:
        """The name of the default branch, or "" when not known."""
        ...


class InterviewGitHub(IssueReader, CommentReader, Protocol):
    """What the interviews on GitHub need: the issue, its comments and label changes, and one
    comment by its id."""


class DraftGitHub(InterviewGitHub, Protocol):
    """What the issue interview needs beyond that: writing its draft onto the issue."""

    def create_issue(
        self, title: str, body: str, labels: list[str], milestone: int | None = None
    ) -> int:
        """Open an issue and return its number."""
        ...

    def edit_issue(
        self, number: int, *, title: str, body: str, milestone: int | None = None
    ) -> None:
        """Replace an issue's title and body, and set its milestone when one is given."""
        ...

    def label_names(self) -> list[str]:
        """The names of the repository's labels."""
        ...

    def open_milestones(self) -> dict[str, int]:
        """The number of each open milestone, by its name."""
        ...

    def issues_by(self, login: str) -> list[Issue]:
        """The issues this account opened, open and closed."""
        ...


class ArchitectureGitHub(IssueReader, ReviewGitHub, Protocol):
    """What the architecture review needs beyond the shared reads: writing issues."""

    def update_issue(self, number: int, *, body: str | None = None, close: bool = False) -> None:
        """Replace an issue's body, and close it (as not planned) when close is set."""
        ...
