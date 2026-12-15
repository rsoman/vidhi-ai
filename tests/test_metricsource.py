"""Unit tests for reading metrics data from GitHub, with a mocked transport (no network)."""

import httpx

from vidhi.adapters.github_rest import GitHubClient
from vidhi.adapters.metrics_source import GitHubMetricsSource

SPEC = "- **AC1** One.\n- **AC2** Two.\n"


def _pr(number: int, *, merged: bool, body: str = "") -> dict[str, object]:
    """One PR as GitHub lists it."""
    return {
        "number": number,
        "title": f"PR {number}",
        "state": "closed",
        "labels": [{"name": "owner:ai"}],
        "created_at": "2026-12-01T10:00:00Z",
        "merged_at": "2026-12-01T12:00:00Z" if merged else None,
        "body": body,
        "head": {"sha": f"head{number}"},
    }


def handler(request: httpx.Request) -> httpx.Response:
    """A fake GitHub: fixed answers per path, and the spec file only at the PR head."""
    path = request.url.path.removeprefix("/repos/acme/example")
    routes: dict[str, object] = {
        "/pulls": [_pr(1, merged=True), _pr(2, merged=False, body="Builds specs/009-vocab.md")],
        "/pulls/1": {"additions": 10, "deletions": 5},
        "/pulls/2": {"additions": 1, "deletions": 1},
        "/issues/1/comments": [
            {"id": 9, "body": "hi", "user": {"login": "x"}, "created_at": "2026-12-01T11:00:00Z"}
        ],
        "/issues/2/comments": [],
        "/pulls/1/commits": [
            {"sha": "c0", "commit": {"committer": {"date": "2026-12-01T09:55:00Z"}}},
            {"sha": "c1", "commit": {"committer": {"date": "2026-12-01T10:05:00Z"}}},
            {"sha": "c2", "commit": {"committer": {"date": "2026-12-01T11:30:00Z"}}},
        ],
        "/commits/c0/check-runs": {"total_count": 0, "check_runs": []},
        "/pulls/2/commits": [],
        "/commits/c1/check-runs": {
            "total_count": 2,
            "check_runs": [{"conclusion": "success"}, {"conclusion": None}],
        },
        "/pulls/1/files": [{"filename": "specs/002-harness-v1.md"}, {"filename": "a.py"}],
        "/pulls/2/files": [{"filename": "b.py"}],
        "/issues": [
            {"number": 5, "body": "Defect from #1"},
            {"number": 6, "body": "Defect from #2", "pull_request": {}},
        ],
    }
    if path == "/contents/specs/002-harness-v1.md":
        assert request.url.params["ref"] == "head1"
        assert request.headers["Accept"] == "application/vnd.github.raw+json"
        return httpx.Response(200, text=SPEC)
    if path.startswith("/contents/"):
        return httpx.Response(404, json={})
    return httpx.Response(200, json=routes[path])


def source() -> GitHubMetricsSource:
    """A metrics source on the fake GitHub."""
    client = GitHubClient(
        token="t", repository="acme/example", transport=httpx.MockTransport(handler)
    )
    return GitHubMetricsSource(client)


def test_a_merged_pr_is_read_with_commits_checks_comments_and_spec() -> None:
    """A PR is read with its size, commit dates, the first checked commit's checks,
    comment times and its spec."""
    first, second = source().metric_prs()
    assert (first.number, first.state, first.labels) == (1, "merged", ("owner:ai",))
    assert (first.additions, first.deletions) == (10, 5)
    assert first.commit_dates[1:] == ("2026-12-01T10:05:00Z", "2026-12-01T11:30:00Z")
    # c0 was pushed before the PR opened, so CI never ran on it: the first checked commit counts.
    assert first.first_commit_checks == ("success", None)
    assert first.comments[0].created_at == "2026-12-01T11:00:00Z"
    assert first.spec_text == SPEC
    assert second.state == "closed"


def test_a_spec_named_only_in_the_description_that_does_not_exist_gives_none() -> None:
    """A spec path that does not exist at the PR head gives no spec, not an error."""
    second = source().metric_prs()[1]
    assert second.first_commit_checks == ()
    assert second.spec_text is None


def test_escaped_defects_leave_out_pull_requests() -> None:
    """The issues endpoint also lists PRs; they are not escaped defects."""
    assert source().escaped_defect_bodies() == ["Defect from #1"]
