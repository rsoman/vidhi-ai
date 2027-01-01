"""In-memory stand-ins for tests: a GitHub with one pull request, and a metrics source with many.
No network."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace

from vidhi.adapters.github_files import closing_numbers
from vidhi.core.github import (
    Comment,
    GitHubError,
    Issue,
    LabelEvent,
    PullRequest,
)
from vidhi.core.ledger import Ledger
from vidhi.core.pr_record import PrRecord

# Any agent App works; the name is the project's choice (owner review of PR 6).
BOT = "acme-team[bot]"


def full(question: str, recommended: str, other: str, *, why: str = "") -> dict[str, object]:
    """A question with every part the owner needs, and two answers."""
    return {
        "question": question,
        "recommended": recommended,
        "why": why,
        "problem": "It is not settled.",
        "example": "A lesson is saved.",
        "choices": [
            {"answer": answer, "get": "one thing", "cost": "another"}
            for answer in (recommended, other)
        ],
    }


@dataclass
class FakeGitHub:
    """An in-memory stand-in for GitHubClient: one PR, its comments and labels, no network."""

    head_sha: str = "abc1234"
    base_sha: str = "base000"
    # The base branch's name, and whether GitHub can merge it (None while it works this out).
    base_ref: str = ""
    mergeable: bool | None = True
    # Where the PR left the default branch; the base commit unless a test says otherwise.
    merged_from: str = ""
    labels: list[str] = field(default_factory=lambda: ["owner:ai"])
    stored: list[Comment] = field(default_factory=list[Comment])
    author: str = BOT
    # Who the token belongs to (GET /user); the agent App by default.
    viewer: str = BOT
    # Commit statuses posted, oldest first: (sha, state, context, description).
    statuses: list[tuple[str, str, str, str]] = field(
        default_factory=list[tuple[str, str, str, str]]
    )
    # The PR's state as GitHub reports it (spec 004): open or closed, merged, draft, and the
    # repositories its head branch and base branch live in (different for a fork's PR).
    state: str = "open"
    merged: bool = False
    # Whether the PR is a draft; mark_ready turns it off.
    draft: bool = False
    head_repo: str = "acme/example"
    # The name of the PR's branch.
    head_ref: str = ""
    base_repo: str = "acme/example"
    # Every label added or taken off, oldest first, with who did it (the issue events API).
    events: list[LabelEvent] = field(default_factory=list[LabelEvent])
    # The paths the PR changes, for the review's choice between code review and spec review.
    files: list[str] = field(default_factory=list[str])
    # The text of files on the PR's head, by path. "h1:path" holds the text at commit h1 only.
    contents: dict[str, str] = field(default_factory=dict[str, str])
    # Commits the harness made: (branch, parent, files, message); and the issue the PR closes.
    commits: list[tuple[str, str, dict[str, str], str]] = field(
        default_factory=list[tuple[str, str, dict[str, str], str]]
    )
    closes: int | None = None
    # When True, every comment edit fails, as when GitHub refuses the save (spec 006 AC13).
    refuse_updates: bool = False
    # Issues opened through the client: (number, title, body, labels).
    issues_made: list[tuple[int, str, str, list[str]]] = field(
        default_factory=list[tuple[int, str, str, list[str]]]
    )

    def ticket_title(self, number: int) -> str:
        """The title of the one PR."""
        return "The example ticket"

    def issues_in(self, description: str) -> tuple[int, ...]:
        """Every issue a PR description closes, lowest first."""
        return tuple(sorted(closing_numbers(description)))

    def comments(self, pr: int) -> list[Comment]:
        """Every stored comment, oldest first."""
        return list(self.stored)

    def list_comments(self, pr: int) -> list[tuple[int, str]]:
        """(id, body) of every stored comment."""
        return [(comment.id, comment.body) for comment in self.stored]

    def create_comment(self, pr: int, body: str) -> int:
        """Store a comment as posted by self.author and return its id (never reused, even after
        a delete)."""
        new_id = max((c.id for c in self.stored), default=0) + 1
        self.stored.append(Comment(id=new_id, body=body, author=self.author))
        return new_id

    def update_comment(self, comment_id: int, body: str) -> None:
        """Replace the text of one stored comment, keeping its author; fails when refuse_updates
        is set."""
        if self.refuse_updates:
            raise GitHubError("GitHub answered 403 for /repos/acme/example/issues/comments")
        self.stored = [
            Comment(id=c.id, body=body, author=c.author) if c.id == comment_id else c
            for c in self.stored
        ]

    def add_labels(self, pr: int, labels: list[str]) -> None:
        """Add labels the PR does not have yet, recorded as added by self.author."""
        for label in labels:
            if label not in self.labels:
                self.labels.append(label)
                self.events.append(LabelEvent("labeled", label, self.author))

    def remove_label(self, pr: int, label: str) -> None:
        """Take a label off, recorded as removed by self.author; a missing label is no error."""
        if label in self.labels:
            self.labels.remove(label)
            self.events.append(LabelEvent("unlabeled", label, self.author))

    def label_events(self, pr: int) -> list[LabelEvent]:
        """Every label change so far, oldest first."""
        return list(self.events)

    def delete_comment(self, comment_id: int) -> None:
        """Remove one stored comment."""
        self.stored = [c for c in self.stored if c.id != comment_id]

    def mark_ready(self, pr: int) -> None:
        """Mark the draft PR ready for review."""
        self.draft = False

    def convert_to_draft(self, pr: int) -> None:
        """Turn the ready PR back into a draft."""
        self.draft = True

    def pull_request(self, pr: int) -> PullRequest:
        """The PR with the configured commits, labels, draft and open state, and repositories."""
        return PullRequest(
            number=pr,
            head_sha=self.head_sha,
            labels=tuple(self.labels),
            base_sha=self.base_sha,
            base_ref=self.base_ref,
            mergeable=self.mergeable,
            state=self.state,
            merged=self.merged,
            draft=self.draft,
            head_repo=self.head_repo,
            head_ref=self.head_ref,
            base_repo=self.base_repo,
        )

    def viewer_login(self) -> str:
        """The login the token signs in as."""
        return self.viewer

    def changed_files(self, pr: int) -> list[str]:
        """The paths the PR changes."""
        return list(self.files)

    def merge_base(self, base: str, head: str) -> str:
        """The commit where the two branches parted."""
        return self.merged_from or base

    def file_text(self, path: str, ref: str) -> str | None:
        """A file's text, or None when the commit does not have it. A file is new in the PR unless
        "<base commit>:path" holds its earlier text."""
        if ref == self.base_sha and ref != self.head_sha:
            return self.contents.get(f"{ref}:{path}")
        return self.contents.get(f"{ref}:{path}", self.contents.get(path))

    def folder_files(self, folder: str, ref: str) -> list[str]:
        """The paths of the stored files in a folder."""
        return sorted(path for path in self.contents if path.startswith(folder))

    def commit_files(self, branch: str, parent: str, files: dict[str, str], message: str) -> str:
        """Record a commit, and store its files as the branch's new content."""
        self.commits.append((branch, parent, files, message))
        self.contents.update(files)
        self.head_sha = f"commit{len(self.commits)}"
        return self.head_sha

    def issue_closed_by(self, pr: int) -> int | None:
        """The issue the PR closes."""
        return self.closes

    def pulls_closing(self, issue: int) -> list[PullRequest]:
        """The PR, when it closes this issue."""
        return [self.pull_request(1)] if self.closes == issue else []

    def issues_closed(self, pr: int) -> tuple[int, ...]:
        """The one issue the PR closes."""
        return (self.closes,) if self.closes else ()

    def create_issue(self, title: str, body: str, labels: list[str]) -> int:
        """Open an issue and return its number."""
        number = 90 + len(self.issues_made)
        self.issues_made.append((number, title, body, labels))
        return number

    def labeled_issues(self, label: str, state: str = "open") -> list[Issue]:
        """The issues opened through the client with this label."""
        return [
            Issue(number, tuple(labels), "open", title, body)
            for number, title, body, labels in self.issues_made
            if label in labels
        ]

    def create_status(self, sha: str, *, state: str, context: str, description: str) -> None:
        """Record a commit status as posted."""
        self.statuses.append((sha, state, context, description))

    def comment(self, comment_id: int) -> Comment:
        """One stored comment by its id; GitHub's 404 when there is none."""
        for stored in self.stored:
            if stored.id == comment_id:
                return stored
        raise GitHubError(f"GitHub answered 404 for comment {comment_id}", status=404)

    def post_as(self, author: str, body: str) -> None:
        """Store a comment as if another account posted it (the owner, mallory...)."""
        new_id = max((c.id for c in self.stored), default=0) + 1
        self.stored.append(Comment(id=new_id, body=body, author=author))


# When the metrics source's PRs were opened.
OPENED = "2026-12-01T10:00:00Z"


@dataclass
class FakeSource:
    """The PRs and issues the metrics read, built up by the Given steps."""

    prs: dict[int, PrRecord] = field(default_factory=dict[int, PrRecord])
    ledgers: dict[int, Ledger] = field(default_factory=dict[int, Ledger])
    escaped: list[str] = field(default_factory=list[str])
    clock: int = 0

    def pr(self, number: int) -> PrRecord:
        """The PR with this number, created as a plain open PR the first time it is asked for."""
        if number not in self.prs:
            self.prs[number] = PrRecord(
                number=number,
                title=f"PR {number}",
                state="open",
                labels=(),
                created_at=OPENED,
                merged_at=None,
                additions=0,
                deletions=0,
                comments=(),
                commit_dates=(),
                first_commit_checks=(),
                spec_text=None,
            )
        return self.prs[number]

    def update(self, number: int, **changes: object) -> None:
        """Replace some fields of a PR (it is frozen, so a new record takes its place)."""
        self.prs[number] = replace(self.pr(number), **changes)  # type: ignore[arg-type]

    def comment(self, number: int, body: str, author: str = BOT, at: str | None = None) -> None:
        """Add a comment to a PR, each one a minute after the last unless at says when."""
        self.clock += 1
        when = at or f"2026-12-01T11:{self.clock:02d}:00Z"
        pr = self.pr(number)
        new = Comment(id=self.clock, body=body, author=author, created_at=when)
        self.update(number, comments=(*pr.comments, new))

    def metric_prs(self) -> list[PrRecord]:
        """The PRs, each with its ledger (if any) added as a comment by the agent App."""
        records = dict(self.prs)
        for number, ledger in self.ledgers.items():
            body = ledger.to_comment("example")
            ledger_comment = Comment(id=999, body=body, author=BOT, created_at=OPENED)
            pr = records[number]
            records[number] = replace(pr, comments=(*pr.comments, ledger_comment))
        return list(records.values())

    def escaped_defect_bodies(self) -> list[str]:
        """The escaped-defect issue bodies the Given steps added."""
        return list(self.escaped)


def approve_plan(github: FakeGitHub, approver: str = "the-owner") -> None:
    """Add a finished plan run, its challenge and the approver's approval, so the tests step may
    start."""
    for step in ("plan", "plan-challenge"):
        github.post_as(
            BOT,
            f"<!-- harness-run v1 project=example role=engineer step={step} round=1 outcome=ok -->",
        )
    github.post_as(approver, "/approve-plan")


# Each review step with the name in its comment's hidden line.
REVIEW_LINES = {
    "spec-review": "spec-review",
    "review-tests": "test-review",
    "bug-check": "bug-check",
    "review": "review",
    "qa": "qa",
}


def leave_result(github: FakeGitHub, step: str, added: int = 0) -> None:
    """Post what the team leaves at the end of a step; a review names the findings it added."""
    body = f"The {step} step is done."
    if step in REVIEW_LINES:
        counts = f"blocking=0 nonblocking={added}"
        body += f"\n<!-- harness-{REVIEW_LINES[step]} v1 project=example {counts} -->"
    github.create_comment(7, body)


def with_result[**P, R](github: FakeGitHub, step: str, act: Callable[P, R]) -> Callable[P, R]:
    """The stand-in for Claude, which also leaves the step's result once it has acted."""

    def run(*args: P.args, **kwargs: P.kwargs) -> R:
        """Act, then post the result."""
        before = _finding_count(github)
        earlier = [f.id for ledger in _lists(github) for f in ledger.unclosed()]
        answer = act(*args, **kwargs)
        if step in REVIEW_LINES and step != "spec-review":
            _look_at(github, earlier)
        leave_result(github, step, _finding_count(github) - before)
        return answer

    return run


def _finding_count(github: FakeGitHub) -> int:
    """How many findings the PR's list holds."""
    return sum(len(found.findings) for found in _lists(github))


def _lists(github: FakeGitHub) -> list[Ledger]:
    """The findings lists on the PR."""
    found = [Ledger.from_comment(c.body, project="example") for c in github.stored]
    return [ledger for ledger in found if ledger is not None]


def _look_at(github: FakeGitHub, ids: list[str]) -> None:
    """Say "not fixed" for each of these findings, as a round must."""
    for comment in github.stored:
        ledger = Ledger.from_comment(comment.body, project="example")
        if ledger is None:
            continue
        for finding_id in ids:
            found = ledger.get(finding_id)
            if found.status not in ("resolved", "dismissed", "deferred") and not found.asks_owner:
                ledger = ledger.check(finding_id, fixed=False)
        github.update_comment(comment.id, ledger.to_comment("example"))
