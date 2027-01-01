"""An in-memory GitHub for the architecture review tests: issues with bodies and comments. No
network."""

from dataclasses import dataclass, field, replace

from vidhi.core.github import Comment, Issue, LabelEvent, PullRequest

from .fakes import BOT

OWNER = "owner"


@dataclass
class Hub:
    """Report issues and PRs with their comments, and what the review reads about merges."""

    issues: dict[int, Issue] = field(default_factory=dict[int, Issue])
    said: dict[int, list[Comment]] = field(default_factory=dict[int, list[Comment]])
    events: dict[int, list[LabelEvent]] = field(default_factory=dict[int, list[LabelEvent]])
    next_number: int = 40
    next_id: int = 500

    def clock(self) -> str:
        """A time that grows with every call, as the issues are created."""
        self.next_id += 1
        return f"2026-12-16T10:{self.next_id % 3600 // 60:02d}:{self.next_id % 60:02d}Z"

    def add_report(
        self, body: str, *, author: str = BOT, state: str = "open", created_at: str | None = None
    ) -> int:
        """An existing report issue, as an earlier review left it."""
        self.next_number += 1
        number = self.next_number
        when = created_at or self.clock()
        self.issues[number] = Issue(
            number, ("ai:architecture-review",), state, body=body, author=author, created_at=when
        )
        return number

    def comments(self, pr: int) -> list[Comment]:
        return list(self.said.get(pr, []))

    def list_comments(self, pr: int) -> list[tuple[int, str]]:
        return [(c.id, c.body) for c in self.comments(pr)]

    def create_comment(self, pr: int, body: str, author: str = BOT) -> int:
        self.next_id += 1
        self.said.setdefault(pr, []).append(Comment(self.next_id, body, author))
        return self.next_id

    def update_comment(self, comment_id: int, body: str) -> None:
        raise AssertionError("not used")

    def delete_comment(self, comment_id: int) -> None:
        for number, items in self.said.items():
            self.said[number] = [c for c in items if c.id != comment_id]

    def add_labels(self, pr: int, labels: list[str]) -> None:
        raise AssertionError("the review adds no label")

    def remove_label(self, pr: int, label: str) -> None:
        raise AssertionError("the review removes no label")

    def convert_to_draft(self, pr: int) -> None:
        """Turn the ready PR back into a draft."""

    def mark_ready(self, pr: int) -> None:
        raise AssertionError("not used")

    def create_status(self, sha: str, *, state: str, context: str, description: str) -> None:
        raise AssertionError("the review sets no status")

    def pull_request(self, pr: int) -> PullRequest:
        return PullRequest(pr, "h1", (), merged=True, state="closed")

    def viewer_login(self) -> str:
        return BOT

    def merge_base(self, base: str, head: str) -> str:
        """The commit where the two branches parted."""
        return base

    def folder_files(self, folder: str, ref: str) -> list[str]:
        """Not used by the architecture review."""
        return []

    def commit_files(self, branch: str, parent: str, files: dict[str, str], message: str) -> str:
        """Not used by the architecture review."""
        return ""

    def issue_closed_by(self, pr: int) -> int | None:
        """Not used by the architecture review."""
        return None

    def pulls_closing(self, issue: int) -> list[PullRequest]:
        """Not used by the architecture review."""
        return []

    def issues_closed(self, pr: int) -> tuple[int, ...]:
        """No PR closes a report."""
        return ()

    def file_text(self, path: str, ref: str) -> str | None:
        """No file has text here: the architecture review reads none from GitHub."""
        return None

    def changed_files(self, pr: int) -> list[str]:
        return []

    def label_events(self, pr: int) -> list[LabelEvent]:
        return list(self.events.get(pr, []))

    def ticket_title(self, number: int) -> str:
        """The title of an issue, "" when there is no such issue."""
        found = self.issues.get(number)
        return found.title if found else ""

    def create_issue(self, title: str, body: str, labels: list[str]) -> int:
        self.next_number += 1
        self.issues[self.next_number] = Issue(
            self.next_number,
            tuple(labels),
            "open",
            title=title,
            body=body,
            author=BOT,
            created_at=self.clock(),
        )
        return self.next_number

    def update_issue(self, number: int, *, body: str | None = None, close: bool = False) -> None:
        issue = self.issues[number]
        self.issues[number] = replace(
            issue,
            body=issue.body if body is None else body,
            state="closed" if close else issue.state,
        )

    def issue(self, number: int) -> Issue:
        return self.issues[number]

    def labeled_issues(self, label: str, state: str = "open") -> list[Issue]:
        found = [i for i in self.issues.values() if label in i.labels and state in ("all", i.state)]
        return sorted(found, key=lambda issue: issue.number, reverse=True)
