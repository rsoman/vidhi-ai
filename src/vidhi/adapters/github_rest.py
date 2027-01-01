"""A small GitHub client with only what the harness needs. Lists are read page by page, so nothing
is cut off.
"""

from datetime import UTC, datetime
from typing import Any, cast
from urllib.parse import quote

import httpx

from vidhi.adapters import github_files
from vidhi.core.github import Comment, GitHubError, LabelEvent, PullRequest
from vidhi.core.secret_scan import mask

PAGE_SIZE = 100
# One GraphQL change of a pull request's draft state ($id is the PR's node id).
_DRAFT_CHANGE = (
    "mutation($id: ID!) {{ {}(input: {{pullRequestId: $id}}) {{ pullRequest {{ isDraft }} }} }}"
)
READY_MUTATION = _DRAFT_CHANGE.format("markPullRequestReadyForReview")
DRAFT_MUTATION = _DRAFT_CHANGE.format("convertPullRequestToDraft")


class GitHubClient:
    """The real GitHub client, for one repository and one token."""

    def __init__(
        self, *, token: str, repository: str, transport: httpx.BaseTransport | None = None
    ) -> None:
        """Set up the connection for repository "owner/name". transport is used by tests."""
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
        raise_for(response)
        return response.json()

    def get_text(self, path: str, params: dict[str, str] | None = None) -> str | None:
        """The text of a file at a commit or branch, or None if there is none."""
        response = self._call(
            "GET", path, params=params, headers={"Accept": "application/vnd.github.raw+json"}
        )
        if response.status_code == 404:
            return None
        raise_for(response)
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
        """Post a comment on the PR and return its id. Secret-looking values are masked first: every
        post the harness makes goes through here or update_comment.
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
        """Remove a label from the PR. A label that is not there is fine."""
        path = f"/repos/{self._repo}/issues/{pr}/labels/{quote(label, safe=':')}"
        response = self._call("DELETE", path)
        if response.status_code != 404:
            raise_for(response)

    def mark_ready(self, pr: int) -> None:
        """Mark a draft PR ready for review."""
        self._change_draft(pr, READY_MUTATION, "ready")

    def convert_to_draft(self, pr: int) -> None:
        """Turn a ready PR back into a draft."""
        self._change_draft(pr, DRAFT_MUTATION, "a draft")

    def _change_draft(self, pr: int, mutation: str, wanted: str) -> None:
        """Send one change of a PR's draft state."""
        node = self._send("GET", f"/repos/{self._repo}/pulls/{pr}", None).get("node_id")
        payload = {"query": mutation, "variables": {"id": node}}
        # GitHub can only change a draft through this second interface (GraphQL), and it reports
        # errors inside a successful answer.
        answer = self._send("POST", "/graphql", payload)
        errors = cast(list[dict[str, Any]], answer.get("errors") or [])
        if errors:
            messages = "; ".join(str(error.get("message", "")) for error in errors)
            raise GitHubError(f"GitHub refused to mark PR {pr} {wanted}: {messages}")

    def changed_files(self, pr: int) -> list[str]:
        """The paths the PR changes."""
        items = self._pages(f"/repos/{self._repo}/pulls/{pr}/files")
        return [str(item["filename"]) for item in items]

    def merge_base(self, base: str, head: str) -> str:
        """The commit where the branch at head left the branch at base."""
        data = self._send("GET", f"/repos/{self._repo}/compare/{base}...{head}", None)
        return str(data["merge_base_commit"]["sha"])

    def file_text(self, path: str, ref: str) -> str | None:
        """A file's text at one commit, or None when it is not there."""
        return self.get_text(f"/repos/{self._repo}/contents/{path}", {"ref": ref})

    def folder_files(self, folder: str, ref: str) -> list[str]:
        """The paths of the files in a folder at one commit."""
        return github_files.folder_files(self._send, self._repo, folder, ref)

    def commit_files(self, branch: str, parent: str, files: dict[str, str], message: str) -> str:
        """Add one commit with these files to a branch that is still at parent, and return it."""
        return github_files.commit_files(
            self._send, self._repo, branch=branch, parent=parent, files=files, message=message
        )

    def issue_closed_by(self, pr: int) -> int | None:
        """The issue the PR belongs to: the lowest one it closes, or None."""
        return next(iter(self.issues_closed(pr)), None)

    def issues_closed(self, pr: int) -> tuple[int, ...]:
        """Every issue the PR closes, lowest first."""
        return github_files.issues_closed(self._send, self._repo, pr)

    def issues_in(self, description: str) -> tuple[int, ...]:
        """Every issue a PR description already read closes, lowest first."""
        return github_files.closed_issues(self._send, self._repo, description)

    def pulls_closing(self, issue: int) -> list[PullRequest]:
        """Every PR, open or closed, with a closing line for the issue."""
        items = self._pages(f"/repos/{self._repo}/pulls", {"state": "all"})
        return [self.pull_request(n) for n in github_files.pulls_naming(items, issue)]

    def label_events(self, pr: int) -> list[LabelEvent]:
        """Every label added to or removed from the PR, oldest first."""
        events: list[LabelEvent] = []
        for item in self._pages(f"/repos/{self._repo}/issues/{pr}/events"):
            action = str(item.get("event", ""))
            if action in ("labeled", "unlabeled"):
                label = cast(dict[str, Any], item.get("label") or {})
                actor = cast(dict[str, Any], item.get("actor") or {})
                events.append(
                    LabelEvent(
                        action,
                        str(label.get("name", "")),
                        str(actor.get("login", "")),
                        str(item.get("created_at") or ""),
                    )
                )
        return events

    def delete_comment(self, comment_id: int) -> None:
        """Delete one comment (the review removes a ledger that a review that did not finish
        created)."""
        response = self._call("DELETE", f"/repos/{self._repo}/issues/comments/{comment_id}")
        raise_for(response)

    def create_status(self, sha: str, *, state: str, context: str, description: str) -> None:
        """Set a status such as success or failure on a commit."""
        # GitHub refuses a description longer than 140 characters.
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
            base_ref=str(data["base"].get("ref", "")),
            mergeable=cast(bool | None, data.get("mergeable")),
            labels=tuple(str(label["name"]) for label in labels),
            state=str(data.get("state", "open")),
            merged=bool(data.get("merged", False)),
            draft=bool(data.get("draft", False)),
            head_repo=str(head_repo.get("full_name", "")),
            base_repo=str(base_repo.get("full_name", "")),
            head_ref=str(data["head"].get("ref", "")),
        )

    def viewer_login(self) -> str:
        """The login of the token's owner. An App token is refused, so it can never pass as the
        owner.
        """
        return str(self._send("GET", "/user", None).get("login", ""))

    def _pages(self, path: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
        """Read a list from GitHub page by page."""
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            query = {**(params or {}), "per_page": str(PAGE_SIZE), "page": str(page)}
            response = self._call("GET", path, params=query)
            raise_for(response)
            batch = cast(list[dict[str, Any]], response.json())
            items.extend(batch)
            if len(batch) < PAGE_SIZE:
                return items
            page += 1

    def _send(self, method: str, path: str, payload: dict[str, Any] | None) -> dict[str, Any]:
        """Send one request and return its JSON object ({} when the answer has no body or is not an
        object). A refusal raises GitHubError through raise_for.
        """
        response = self._call(method, path, json=payload)
        raise_for(response)
        body: Any = response.json() if response.content else {}
        return cast(dict[str, Any], body) if isinstance(body, dict) else {}

    def _call(self, method: str, path: str, **options: Any) -> httpx.Response:
        """One request. A network failure becomes a GitHubError that never holds the token."""
        try:
            return self._http.request(method, path, **options)
        except httpx.HTTPError as error:
            name = type(error).__name__
            raise GitHubError(f"Could not reach GitHub for {path}: {name}") from error


def _login(item: dict[str, Any]) -> str:
    """The login of the comment's author, or "" for a deleted account (GitHub sends no user)."""
    user = cast(dict[str, Any], item.get("user") or {})
    return str(user.get("login", ""))


def raise_for(response: httpx.Response) -> None:
    """Raise a plain error if GitHub refused the request."""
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
