"""An in-memory GitHub for tests: comments, labels and one pull request. No network."""

from dataclasses import dataclass, field

from vidhi.github import Comment, PullRequest

# Any agent App works; the name is the project's choice (owner review of PR 6).
BOT = "acme-team[bot]"


@dataclass
class FakeGitHub:
    """An in-memory stand-in for GitHubClient: one PR, its comments and labels, no network."""

    head_sha: str = "abc1234"
    labels: list[str] = field(default_factory=lambda: ["owner:ai"])
    stored: list[Comment] = field(default_factory=list[Comment])
    author: str = BOT
    # Who the token belongs to (GET /user); the agent App by default.
    viewer: str = BOT

    def comments(self, pr: int) -> list[Comment]:
        """Every stored comment, oldest first."""
        return list(self.stored)

    def list_comments(self, pr: int) -> list[tuple[int, str]]:
        """(id, body) of every stored comment."""
        return [(comment.id, comment.body) for comment in self.stored]

    def create_comment(self, pr: int, body: str) -> int:
        """Store a comment as posted by self.author and return its id."""
        new_id = len(self.stored) + 1
        self.stored.append(Comment(id=new_id, body=body, author=self.author))
        return new_id

    def update_comment(self, comment_id: int, body: str) -> None:
        """Replace the text of one stored comment, keeping its author."""
        self.stored = [
            Comment(id=c.id, body=body, author=c.author) if c.id == comment_id else c
            for c in self.stored
        ]

    def add_labels(self, pr: int, labels: list[str]) -> None:
        """Add labels the PR does not have yet."""
        self.labels.extend(label for label in labels if label not in self.labels)

    def pull_request(self, pr: int) -> PullRequest:
        """The PR with the configured head commit and labels."""
        return PullRequest(number=pr, head_sha=self.head_sha, labels=tuple(self.labels))

    def viewer_login(self) -> str:
        """The login the token signs in as."""
        return self.viewer

    def post_as(self, author: str, body: str) -> None:
        """Store a comment as if another account posted it (the owner, mallory...)."""
        self.stored.append(Comment(id=len(self.stored) + 1, body=body, author=author))
