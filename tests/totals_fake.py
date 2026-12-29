"""An in-memory GitHub with several issues and PRs, for the totals of a ticket. No network."""

from dataclasses import dataclass, field, replace

from tests.fakes import BOT, FakeGitHub
from vidhi.core.context import PrContext
from vidhi.core.github import ClosingLines, Comment, GitHubError, Issue, LabelEvent, PullRequest
from vidhi.core.project import Project
from vidhi.core.run_record import Usage, format_record

OWNER = "the-owner"
APPROVERS = frozenset({OWNER})
TRUSTED = frozenset({BOT, OWNER})
HEADING = "**Team status**"


@dataclass
class Hub(FakeGitHub):
    """Every issue and PR with its own comments. A number in pulls is a PR with the issues it
    closes; the other numbers are issues."""

    places: dict[int, list[Comment]] = field(default_factory=dict[int, list[Comment]])
    pulls: dict[int, tuple[int, ...]] = field(default_factory=dict[int, tuple[int, ...]])
    merged_pulls: set[int] = field(default_factory=set[int])
    closed_pulls: set[int] = field(default_factory=set[int])
    # Numbers GitHub does not have, places it will not list, and places it will not write on.
    missing: set[int] = field(default_factory=set[int])
    unreadable: set[int] = field(default_factory=set[int])
    unwritable: set[int] = field(default_factory=set[int])
    # Numbers whose closing lines cannot be read, and whether the list of PRs is refused.
    unlisted: set[int] = field(default_factory=set[int])
    no_pull_list: bool = False
    last_id: int = 0

    def comments(self, pr: int) -> list[Comment]:
        """The comments of one place, or a refusal."""
        if pr in self.unreadable:
            raise GitHubError(refusal(pr), status=403)
        return list(self.places.get(pr, []))

    def list_comments(self, pr: int) -> list[tuple[int, str]]:
        """(id, body) of the comments of one place."""
        return [(comment.id, comment.body) for comment in self.comments(pr)]

    def put(self, number: int, body: str, author: str = BOT) -> int:
        """Store a comment on a place, whatever the place allows."""
        self.last_id += 1
        self.places.setdefault(number, []).append(Comment(self.last_id, body, author))
        return self.last_id

    def create_comment(self, pr: int, body: str) -> int:
        """Post a comment, unless the place takes no writes."""
        if pr in self.unwritable:
            raise GitHubError(refusal(pr), status=403)
        return self.put(pr, body, self.author)

    def update_comment(self, comment_id: int, body: str) -> None:
        """Change one comment, unless its place takes no writes."""
        for number, comments in self.places.items():
            for index, comment in enumerate(comments):
                if comment.id != comment_id:
                    continue
                if number in self.unwritable:
                    raise GitHubError(refusal(number), status=403)
                comments[index] = replace(comment, body=body)

    def comment(self, comment_id: int) -> Comment:
        """One comment by its id."""
        for comments in self.places.values():
            for comment in comments:
                if comment.id == comment_id:
                    return comment
        raise GitHubError(f"GitHub answered 404 for comment {comment_id}", status=404)

    def closing_lines(self, number: int) -> ClosingLines | None:
        """What a number closes, or None when GitHub does not have it."""
        if number in self.unlisted:
            raise GitHubError(refusal(number), status=403)
        if number in self.missing:
            return None
        return ClosingLines(number, number in self.pulls, self.pulls.get(number, ()))

    def closers(self, issue: int) -> list[ClosingLines]:
        """The PRs that name the issue, unless the list is refused."""
        if self.no_pull_list:
            raise GitHubError(refusal(issue), status=403)
        return self._naming(issue)

    def _naming(self, issue: int) -> list[ClosingLines]:
        """The PRs that name the issue."""
        return [
            ClosingLines(number, True, closes)
            for number, closes in self.pulls.items()
            if issue in closes
        ]

    def issue_closed_by(self, pr: int) -> int | None:
        """The first issue the PR closes."""
        closes = self.pulls.get(pr, ())
        return closes[0] if closes else None

    def pulls_closing(self, issue: int) -> list[PullRequest]:
        """The PRs that close the issue."""
        return [self.pull_request(closer.number) for closer in self._naming(issue)]

    def pull_request(self, pr: int) -> PullRequest:
        """One PR with its state."""
        found = super().pull_request(pr)
        closed = pr in self.closed_pulls or pr in self.merged_pulls
        return replace(found, state="closed" if closed else "open", merged=pr in self.merged_pulls)

    def issue(self, number: int) -> Issue:
        """One open issue with the hub's labels, opened by the approver."""
        return Issue(number, tuple(self.labels), title="Save a lesson", author=OWNER)

    def label_events(self, pr: int) -> list[LabelEvent]:
        """Each label, put on by the approver."""
        return [LabelEvent("labeled", label, OWNER) for label in self.labels]

    def create_issue(
        self, title: str, body: str, labels: list[str], milestone: int | None = None
    ) -> int:
        """Open an issue."""
        return super().create_issue(title, body, labels)

    def edit_issue(
        self, number: int, *, title: str, body: str, milestone: int | None = None
    ) -> None:
        """No test changes an issue."""

    def label_names(self) -> list[str]:
        """The repository's labels."""
        return list(self.labels)

    def open_milestones(self) -> dict[str, int]:
        """No milestone is open."""
        return {}

    def issues_by(self, login: str) -> list[Issue]:
        """No issue was opened before."""
        return []


def refusal(number: int) -> str:
    """What GitHub says when it refuses a place."""
    return f"GitHub answered 403 for /repos/acme/example/issues/{number}/comments"


def context_for(project: Project, hub: Hub) -> PrContext[Hub]:
    """The context of a run that posts to the hub."""
    return PrContext(project, hub, APPROVERS, TRUSTED)


def run_record(
    project: Project,
    *,
    seconds: int = 60,
    turns: int | None = 10,
    cost: float = 0.10,
    step: str = "implement",
    outcome: str = "ok",
    round_number: int = 1,
    harness: str = "h",
    counted: bool = True,
    usage_on: int = 0,
) -> str:
    """A run record as the harness writes it."""
    usage = Usage(turns, seconds, 1, 1, 0, 0, cost, counted=counted, usage_on=usage_on)
    return format_record(
        project,
        role="engineer",
        step=step,
        round_number=round_number,
        harness=harness,
        head="abc",
        usage=usage,
        outcome=outcome,
    )


def status_comments(hub: Hub, number: int) -> list[str]:
    """The status comments of one place."""
    return [c.body for c in hub.places.get(number, []) if "<!-- harness-status v1 " in c.body]


def visible_status(hub: Hub, number: int) -> list[str]:
    """The lines a person sees in the one status comment of a place."""
    bodies = status_comments(hub, number)
    assert len(bodies) == 1, f"{number} has {len(bodies)} status comments"
    return [line for line in bodies[0].splitlines() if line and not line.startswith("<!--")]


def totals_of(hub: Hub, number: int) -> list[str]:
    """The totals lines of a place: the lines that start with a number of runs."""
    lines = [line for body in status_comments(hub, number) for line in body.splitlines()]
    return [
        line
        for line in lines
        if line.split(" ")[1:2] in (["run"], ["runs"])
        or line.split(" ")[1:2] in (["run,"], ["runs,"])
    ]
