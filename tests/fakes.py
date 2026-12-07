"""An in-memory GitHub for tests: comments, labels and one pull request. No network."""

from dataclasses import dataclass, field

from vidhi.github import Comment, PullRequest

# Any agent App works; the name is the project's choice (owner review of PR 6).
BOT = "acme-team[bot]"


@dataclass
class FakeGitHub:
    head_sha: str = "abc1234"
    labels: list[str] = field(default_factory=lambda: ["owner:ai"])
    stored: list[Comment] = field(default_factory=list[Comment])
    author: str = BOT
    # Who the token belongs to (GET /user); the agent App by default.
    viewer: str = BOT

    def comments(self, pr: int) -> list[Comment]:
        return list(self.stored)

    def list_comments(self, pr: int) -> list[tuple[int, str]]:
        return [(comment.id, comment.body) for comment in self.stored]

    def create_comment(self, pr: int, body: str) -> int:
        new_id = len(self.stored) + 1
        self.stored.append(Comment(id=new_id, body=body, author=self.author))
        return new_id

    def update_comment(self, comment_id: int, body: str) -> None:
        self.stored = [
            Comment(id=c.id, body=body, author=c.author) if c.id == comment_id else c
            for c in self.stored
        ]

    def add_labels(self, pr: int, labels: list[str]) -> None:
        self.labels.extend(label for label in labels if label not in self.labels)

    def pull_request(self, pr: int) -> PullRequest:
        return PullRequest(number=pr, head_sha=self.head_sha, labels=tuple(self.labels))

    def viewer_login(self) -> str:
        """The login the token signs in as."""
        return self.viewer

    def post_as(self, author: str, body: str) -> None:
        self.stored.append(Comment(id=len(self.stored) + 1, body=body, author=author))
