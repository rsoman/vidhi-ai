"""Unit tests for the GitHub client, with a mocked transport (no network)."""

import httpx
import pytest

from vidhi.adapters.github_rest import GitHubClient
from vidhi.core.github import GitHubError


def client_with(handler: httpx.MockTransport) -> GitHubClient:
    return GitHubClient(token="t", repository="acme/example", transport=handler)


def test_comments_are_read_across_pages() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        count = 100 if page == 1 else 30
        start = (page - 1) * 100
        items = [
            {"id": start + i, "body": f"c{start + i}", "user": {"login": "someone"}}
            for i in range(count)
        ]
        return httpx.Response(200, json=items)

    comments = client_with(httpx.MockTransport(handler)).comments(7)
    assert len(comments) == 130
    assert comments[0].author == "someone"


def test_refused_token_is_reported() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(401, json={}))
    with pytest.raises(GitHubError, match="refused the token"):
        client_with(transport).comments(7)


def test_rate_limit_says_when_it_resets() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1765000000"}
        )

    with pytest.raises(GitHubError, match="resets at 2025-12-06"):
        client_with(httpx.MockTransport(handler)).comments(7)


def test_too_many_requests_is_a_rate_limit() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(429))
    with pytest.raises(GitHubError, match="rate limit"):
        client_with(transport).comments(7)


def test_labels_are_added() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.content.decode())
        return httpx.Response(200, json=[])

    client_with(httpx.MockTransport(handler)).add_labels(7, ["ai:stuck"])
    assert '"ai:stuck"' in seen[0]


def test_a_network_failure_becomes_a_github_error() -> None:
    """Callers handle one error type: a dropped connection must not leak httpx's own exception."""

    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    client = GitHubClient(token="t", repository="o/r", transport=httpx.MockTransport(fail))
    with pytest.raises(GitHubError, match="reach GitHub"):
        client.pull_request(1)


@pytest.mark.AC10
def test_the_pull_request_has_its_base_commit() -> None:
    """The red check compares a PR's tests with its base commit, read from GET /pulls/<n>."""

    def handler(request: httpx.Request) -> httpx.Response:
        """Answer GET /pulls/7 with a head, a base and one label."""
        return httpx.Response(
            200,
            json={
                "head": {"sha": "abc1234"},
                "base": {"sha": "base000"},
                "labels": [{"name": "x"}],
            },
        )

    pull = client_with(httpx.MockTransport(handler)).pull_request(7)
    assert (pull.head_sha, pull.base_sha, pull.labels) == ("abc1234", "base000", ("x",))


@pytest.mark.AC23
def test_a_commit_status_is_posted_with_a_short_description() -> None:
    """POST /statuses/<sha> with state, context and a description cut to GitHub's 140 limit."""
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Note the path and body, and answer as GitHub does."""
        seen.append((request.url.path, request.content.decode()))
        return httpx.Response(201, json={})

    client_with(httpx.MockTransport(handler)).create_status(
        "abc1234", state="failure", context="harness/walkthrough", description="x" * 200
    )
    ((path, body),) = seen
    assert path == "/repos/acme/example/statuses/abc1234"
    assert '"state":"failure"' in body.replace(" ", "")
    assert '"context":"harness/walkthrough"' in body.replace(" ", "")
    assert '"x"' not in body and "x" * 140 in body and "x" * 141 not in body


def test_a_pull_request_reads_its_state_draft_and_branch_repositories() -> None:
    """Spec 004 AC1, AC6: the review reads whether a PR is open, a draft, and from a fork."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "state": "closed",
                "merged": True,
                "draft": False,
                "labels": [{"name": "re-review"}],
                "head": {"sha": "h1", "repo": None},
                "base": {"sha": "b1", "repo": {"full_name": "acme/example"}},
            },
        )

    pr = client_with(httpx.MockTransport(handler)).pull_request(7)
    assert (pr.state, pr.merged, pr.draft) == ("closed", True, False)
    # A deleted fork has no head repository.
    assert (pr.head_repo, pr.base_repo) == ("", "acme/example")
    assert pr.labels == ("re-review",)


def test_label_events_keep_only_label_changes_with_who_made_them() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/acme/example/issues/7/events"
        return httpx.Response(
            200,
            json=[
                {"event": "labeled", "label": {"name": "x"}, "actor": {"login": "a[bot]"}},
                {"event": "commented", "actor": {"login": "b"}},
                {"event": "unlabeled", "label": {"name": "y"}, "actor": None},
            ],
        )

    events = client_with(httpx.MockTransport(handler)).label_events(7)
    assert [(e.action, e.label, e.actor) for e in events] == [
        ("labeled", "x", "a[bot]"),
        ("unlabeled", "y", ""),
    ]


def test_removing_a_label_the_pr_does_not_have_is_no_error() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(f"{request.method} {request.url.raw_path.decode()}")
        return httpx.Response(404, json={})

    client_with(httpx.MockTransport(handler)).remove_label(7, "needs design")
    assert seen == ["DELETE /repos/acme/example/issues/7/labels/needs%20design"]


def test_deleting_a_comment_and_a_refusal_carries_its_status() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(403, json={}))
    with pytest.raises(GitHubError) as refused:
        client_with(transport).delete_comment(5)
    assert refused.value.status == 403


@pytest.mark.spec056_AC6
@pytest.mark.parametrize("answer", [True, False, None])
def test_a_pull_request_reads_its_base_branch_and_whether_it_can_merge(
    answer: bool | None,
) -> None:
    """GitHub answers null while it is still working out whether the PR can merge."""

    def handler(request: httpx.Request) -> httpx.Response:
        """Answer GET /pulls/7."""
        body = {"mergeable": answer, "head": {"sha": "h1"}, "base": {"sha": "b1", "ref": "main"}}
        return httpx.Response(200, json=body)

    pull = client_with(httpx.MockTransport(handler)).pull_request(7)
    assert (pull.base_ref, pull.mergeable) == ("main", answer)
