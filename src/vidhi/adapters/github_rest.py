"""Small GitHub REST client (plan "Metrics script"): only what the harness needs.

Every list is read page by page (100 per page) until a short page, because GitHub's `--paginate`
style helpers can stop early. Errors are turned into one GitHubError with a plain message.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol, cast
from urllib.parse import quote

import httpx

from vidhi.core.secret_scan import mask

PAGE_SIZE = 100
# The GraphQL mutation that turns a draft PR into one ready for review ($id is the PR's node id).
READY_MUTATION = (
    "mutation($id: ID!) { markPullRequestReadyForReview(input: {pullRequestId: $id}) "
    "{ pullRequest { isDraft } } }"
)


class GitHubError(Exception):
    """GitHub refused or failed a request.

    status is the HTTP status when GitHub answered (401, 403, 404...), None when it could not be
    reached. The review on GitHub reads it to tell a refused token from other failures (spec 004
    AC15).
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
    """The parts of a PR the harness reads: its number, head commit, label names, the base
    commit (the red check compares the PR's tests with it, spec 002 AC10) and whether it is still
    a draft (the ready check marks it ready, spec 006 AC12; the review on GitHub skips drafts).

    The review on GitHub also reads whether it is open or merged, and which repositories its head
    and base branches live in: a head in another repository is a fork's PR (spec 004 AC1, AC6).
    head_repo is "" when the fork was deleted.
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


@dataclass(frozen=True)
class LabelEvent:
    """One label added ("labeled") or taken off ("unlabeled") a PR, and the login that did it.

    Why: the review on GitHub puts back label changes its own agent made during the run, and only
    those (spec 004 AC11).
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


class ReviewGitHub(GitHub, Protocol):
    """What the review on GitHub needs beyond GitHub (spec 004): reading who changed labels, and
    removing a comment (a ledger a review that did not finish created)."""

    def label_events(self, pr: int) -> list[LabelEvent]:
        """Every label added to or taken off the PR, oldest first, with who did it."""
        ...

    def delete_comment(self, comment_id: int) -> None:
        """Delete one comment."""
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

    @property
    def repository(self) -> str:
        """The repository this client reads and writes, as "owner/name"."""
        return self._repo

    def pages(self, path: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
        """Every item of a list endpoint (for example /repos/o/r/pulls), page by page; read-only
        callers such as the metrics use it for endpoints this client has no method for."""
        return self._pages(path, params)

    def get(self, path: str, params: dict[str, str] | None = None) -> Any:
        """One GET request's JSON answer, whatever its shape; a refusal raises GitHubError."""
        response = self._call("GET", path, params=params)
        _raise_for(response)
        return response.json()

    def get_text(self, path: str, params: dict[str, str] | None = None) -> str | None:
        """A file's raw text through the contents API, or None if it does not exist.

        How: the raw media type makes GitHub send the file itself instead of base64 in JSON; 404
        means no such file at that ref, which is an answer, not an error.
        """
        response = self._call(
            "GET", path, params=params, headers={"Accept": "application/vnd.github.raw+json"}
        )
        if response.status_code == 404:
            return None
        _raise_for(response)
        return response.text

    def comments(self, pr: int) -> list[Comment]:
        """Every comment on the PR, read page by page, with its author's login."""
        items = self._pages(f"/repos/{self._repo}/issues/{pr}/comments")
        return [
            Comment(
                id=int(item["id"]),
                body=str(item.get("body") or ""),
                author=_login(item),
                created_at=str(item.get("created_at") or ""),
            )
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

    def remove_label(self, pr: int, label: str) -> None:
        """Take one label off the PR (for example ai:disputed once no dispute is open).

        GitHub answers 404 when the PR does not carry the label; that is the state the caller
        wants, so it is not an error. The name goes into the path percent-encoded.
        """
        path = f"/repos/{self._repo}/issues/{pr}/labels/{quote(label, safe=':')}"
        response = self._call("DELETE", path)
        if response.status_code != 404:
            _raise_for(response)

    def mark_ready(self, pr: int) -> None:
        """Mark a draft PR ready for review.

        Why GraphQL: the REST API cannot change a PR's draft state; the GraphQL mutation
        markPullRequestReadyForReview can, with the same token.

        How: read the PR's node id over REST, send the mutation, and raise GitHubError when the
        answer carries GraphQL errors, which come back with status 200.
        """
        node = self._send("GET", f"/repos/{self._repo}/pulls/{pr}", None).get("node_id")
        payload = {"query": READY_MUTATION, "variables": {"id": node}}
        answer = self._send("POST", "/graphql", payload)
        errors = cast(list[dict[str, Any]], answer.get("errors") or [])
        if errors:
            messages = "; ".join(str(error.get("message", "")) for error in errors)
            raise GitHubError(f"GitHub refused to mark PR {pr} ready: {messages}")

    def label_events(self, pr: int) -> list[LabelEvent]:
        """Every label change on the PR, oldest first, from the issue events list.

        How: read every event page by page, keep "labeled" and "unlabeled" ones, and take the
        label's name and the actor's login from each (a deleted account gives "").
        """
        events: list[LabelEvent] = []
        for item in self._pages(f"/repos/{self._repo}/issues/{pr}/events"):
            action = str(item.get("event", ""))
            if action in ("labeled", "unlabeled"):
                label = cast(dict[str, Any], item.get("label") or {})
                actor = cast(dict[str, Any], item.get("actor") or {})
                events.append(
                    LabelEvent(action, str(label.get("name", "")), str(actor.get("login", "")))
                )
        return events

    def delete_comment(self, comment_id: int) -> None:
        """Delete one comment (the review removes a ledger that a review that did not finish
        created, spec 004 AC12)."""
        response = self._call("DELETE", f"/repos/{self._repo}/issues/comments/{comment_id}")
        _raise_for(response)

    def create_status(self, sha: str, *, state: str, context: str, description: str) -> None:
        """Set the commit status `context` on sha to state (success, failure, pending, error).

        Why a status and not a failing job: a later run, started by the walkthrough comment, can
        turn the same status green, while a red job on the push would stay red. GitHub refuses a
        description over 140 characters, so it is cut there.
        """
        payload = {"state": state, "context": context, "description": description[:140]}
        self._send("POST", f"/repos/{self._repo}/statuses/{sha}", payload)

    def pull_request(self, pr: int) -> PullRequest:
        """Read the PR's head and base commits, labels, draft and open state, and the
        repositories of its branches."""
        data = self._send("GET", f"/repos/{self._repo}/pulls/{pr}", None)
        labels = cast(list[dict[str, Any]], data.get("labels", []))
        # A deleted fork leaves head.repo empty (null), so it reads as "".
        head_repo = cast(dict[str, Any], data["head"].get("repo") or {})
        base_repo = cast(dict[str, Any], data["base"].get("repo") or {})
        return PullRequest(
            number=pr,
            head_sha=str(data["head"]["sha"]),
            base_sha=str(data["base"]["sha"]),
            labels=tuple(str(label["name"]) for label in labels),
            state=str(data.get("state", "open")),
            merged=bool(data.get("merged", False)),
            draft=bool(data.get("draft", False)),
            head_repo=str(head_repo.get("full_name", "")),
            base_repo=str(base_repo.get("full_name", "")),
        )

    def viewer_login(self) -> str:
        """The login of the person the token belongs to.

        Why: some ledger moves are the owner's alone, and the one thing an agent cannot fake is
        the token it holds. An App installation token is refused by GET /user, which raises
        GitHubError here, so it never passes as the owner.
        """
        return str(self._send("GET", "/user", None).get("login", ""))

    def _pages(self, path: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
        """Read a list endpoint page by page.

        Why by hand: helpers that follow GitHub's paging can stop after the first page, silently.
        How: ask for 100 items per page, with any params the caller gives (such as state=all), and
        keep going until a page comes back shorter than that.
        """
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            query = {**(params or {}), "per_page": str(PAGE_SIZE), "page": str(page)}
            response = self._call("GET", path, params=query)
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
        raise GitHubError("GitHub refused the token (401). Check GITHUB_TOKEN.", status=401)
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
        raise GitHubError(
            f"GitHub rate limit reached; it resets at {when}.", status=response.status_code
        )
    raise GitHubError(
        f"GitHub answered {response.status_code} for {response.request.url.path}",
        status=response.status_code,
    )
