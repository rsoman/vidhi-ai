"""The client asks GitHub where a branch left the default branch."""

import httpx
import pytest

from vidhi.adapters.github_rest import GitHubClient


@pytest.mark.spec056_AC5
def test_the_client_reads_the_merge_base_of_two_commits() -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        """Give the compare answer for these two commits only."""
        assert request.url.path == "/repos/acme/example/compare/base1...head1"
        return httpx.Response(200, json={"merge_base_commit": {"sha": "fork1"}})

    client = GitHubClient(
        token="t", repository="acme/example", transport=httpx.MockTransport(answer)
    )
    assert client.merge_base("base1", "head1") == "fork1"
