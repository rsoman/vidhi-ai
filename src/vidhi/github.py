"""Small GitHub REST client (plan "Metrics script"): only what the harness needs.

Every list is read page by page (100 per page) until a short page, because GitHub's `--paginate`
style helpers can stop early. Errors are turned into one GitHubError with a plain message.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol, cast

import httpx

from vidhi.secretscan import mask

PAGE_SIZE = 100


class GitHubError(Exception):
    """GitHub refused or failed a request."""


@dataclass(frozen=True)
class Comment:
    """One PR or issue comment: its id, text and the login that posted it."""

    id: int
    body: str
    author: str


@dataclass(frozen=True)
class PullRequest:
    """The parts of a PR the harness reads: its number, head commit and label names."""

    number: int
    head_sha: str
    labels: tuple[str, ...]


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

    def pull_request(self, pr: int) -> PullRequest:
        """The PR's head commit and labels."""
        ...

    def viewer_login(self) -> str:
        """The login the token signs in as (GET /user)."""
        ...


class GitHubClient:
    """The real GitHub client: REST calls with one token, for one repository.

    Why REST through httpx and not the gh CLI: the same code runs on the owner's machine and in
    Actions, with a token the harness chose (the agent App's), and tests can swap in a mock
    transport so they never reach the network.
    """

    def __init__(
        self, *, token: str, repository: str, transport: httpx.BaseTransport | None = None
    ) -> None:
        """Set up one HTTP client for repository ("owner/name").

        The token goes only into the Authorization header. transport is for tests
        (httpx.MockTransport); real use leaves it None. The 30 s timeout keeps a hung connection
        from stalling a step.
        """
        self._repo = repository
        # Kept only to mask it, should it ever appear in a comment body.
        self._token = token
        self._http = httpx.Client(
            base_url="https://api.github.com",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            transport=transport,
            timeout=30.0,
        )

    def comments(self, pr: int) -> list[Comment]:
        """Every comment on the PR, read page by page, with its author's login."""
        items = self._pages(f"/repos/{self._repo}/issues/{pr}/comments")
        return [
            Comment(id=int(item["id"]), body=str(item.get("body") or ""), author=_login(item))
            for item in items
        ]

    def list_comments(self, pr: int) -> list[tuple[int, str]]:
        """(id, body) of every comment, for the ledger's CommentStore."""
        return [(comment.id, comment.body) for comment in self.comments(pr)]

    def create_comment(self, pr: int, body: str) -> int:
        """Post a comment on the PR and return its id. Secret-looking values are masked first
        (spec 001 AC28): every post the harness makes goes through here or update_comment.
        """
        data = self._send(
            "POST",
            f"/repos/{self._repo}/issues/{pr}/comments",
            {"body": mask(body, known=(self._token,))},
        )
        return int(data["id"])

    def update_comment(self, comment_id: int, body: str) -> None:
        """Replace the text of one comment (the ledger is edited in place), masked too."""
        self._send(
            "PATCH",
            f"/repos/{self._repo}/issues/comments/{comment_id}",
            {"body": mask(body, known=(self._token,))},
        )

    def add_labels(self, pr: int, labels: list[str]) -> None:
        """Add labels to the PR (for example ai:stuck); GitHub keeps the existing ones."""
        self._send("POST", f"/repos/{self._repo}/issues/{pr}/labels", {"labels": labels})

    def pull_request(self, pr: int) -> PullRequest:
        """Read the PR's head commit and label names."""
        data = self._send("GET", f"/repos/{self._repo}/pulls/{pr}", None)
        labels = cast(list[dict[str, Any]], data.get("labels", []))
        return PullRequest(
            number=pr,
            head_sha=str(data["head"]["sha"]),
            labels=tuple(str(label["name"]) for label in labels),
        )

    def viewer_login(self) -> str:
        """The login of the person the token belongs to.

        Why: some ledger moves are the owner's alone, and the one thing an agent cannot fake is
        the token it holds. An App installation token is refused by GET /user, which raises
        GitHubError here, so it never passes as the owner.
        """
        return str(self._send("GET", "/user", None).get("login", ""))

    def _pages(self, path: str) -> list[dict[str, Any]]:
        """Read a list endpoint page by page.

        Why by hand: helpers that follow GitHub's paging can stop after the first page, silently.
        How: ask for 100 items per page and keep going until a page comes back shorter than that.
        """
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            response = self._call("GET", path, params={"per_page": PAGE_SIZE, "page": page})
            _raise_for(response)
            batch = cast(list[dict[str, Any]], response.json())
            items.extend(batch)
            if len(batch) < PAGE_SIZE:
                return items
            page += 1

    def _send(self, method: str, path: str, payload: dict[str, Any] | None) -> dict[str, Any]:
        """Send one request and return its JSON object ({} when the answer has no body or is not an
        object). A refusal raises GitHubError through _raise_for.
        """
        response = self._call(method, path, json=payload)
        _raise_for(response)
        body: Any = response.json() if response.content else {}
        return cast(dict[str, Any], body) if isinstance(body, dict) else {}

    def _call(self, method: str, path: str, **options: Any) -> httpx.Response:
        """One HTTP request; a network failure becomes a GitHubError, so callers handle one type.

        The message names the path only: the token travels in a header and never in it.
        """
        try:
            return self._http.request(method, path, **options)
        except httpx.HTTPError as error:
            name = type(error).__name__
            raise GitHubError(f"Could not reach GitHub for {path}: {name}") from error


def _login(item: dict[str, Any]) -> str:
    """The login of the comment's author, or "" for a deleted account (GitHub sends no user)."""
    user = cast(dict[str, Any], item.get("user") or {})
    return str(user.get("login", ""))


def _raise_for(response: httpx.Response) -> None:
    """Raise GitHubError with a plain message if GitHub refused the request; return otherwise.

    How: 401 means a bad token; 429, or 403 with no requests left, is the rate limit, reported with
    the time it resets; any other 4xx or 5xx names the status and the path (never the token).
    """
    if response.status_code < 400:
        return
    if response.status_code == 401:
        raise GitHubError("GitHub refused the token (401). Check GITHUB_TOKEN.")
    limited = response.status_code == 429 or (
        response.status_code == 403 and response.headers.get("x-ratelimit-remaining") == "0"
    )
    if limited:
        reset = response.headers.get("x-ratelimit-reset")
        when = (
            datetime.fromtimestamp(int(reset), tz=UTC).strftime("%Y-%m-%d %H:%M UTC")
            if reset and reset.isdigit()
            else "an unknown time"
        )
        raise GitHubError(f"GitHub rate limit reached; it resets at {when}.")
    raise GitHubError(f"GitHub answered {response.status_code} for {response.request.url.path}")
