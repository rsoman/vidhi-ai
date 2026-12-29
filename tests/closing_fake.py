"""A stand-in GitHub that reads PR descriptions with the harness's real reader. No network."""

import json
from dataclasses import dataclass
from typing import Any

import httpx

from tests.test_metricsource import handler as base_handler
from tests.test_pipeline import Hub
from vidhi.adapters import github_files
from vidhi.adapters.github_rest import GitHubClient
from vidhi.adapters.metrics_source import GitHubMetricsSource
from vidhi.core.github import GitHubError, PullRequest

REPOSITORY = "acme/example"
# Descriptions that need more than one line, by the words a scenario calls them.
DESCRIPTIONS = {
    "in a code block": "```\nCloses #9\n```",
    "in a hidden comment": "<!--\nCloses #9\n-->",
    "does not fix": "This does not fix #9.",
    "built as planned": "Built as planned. Closes #9",
}


@dataclass
class Described(Hub):
    """The pipeline's stand-in, where a PR's issue comes from its description."""

    def describe(self, number: int, description: str) -> None:
        """Add the PR if it is new, and give it this description."""
        if number not in self.prs:
            self.add_pr(number, 0)
        self.bodies[number] = description

    def send(self, method: str, path: str, content: dict[str, Any] | None) -> dict[str, Any]:
        """One issue or PR as GitHub's issues endpoint answers it."""
        number = int(path.rsplit("/", 1)[1])
        if number in self.prs:
            return {"pull_request": {}, "body": self.bodies[number]}
        if number in self.issues:
            return {}
        raise GitHubError(f"GitHub answered 404 for {number}", status=404)

    def issues_closed(self, pr: int) -> tuple[int, ...]:
        """The issues the PR's description closes."""
        return github_files.issues_closed(self.send, REPOSITORY, pr)

    def issue_closed_by(self, pr: int) -> int | None:
        """The lowest of them."""
        return next(iter(self.issues_closed(pr)), None)

    def pulls_closing(self, issue: int) -> list[PullRequest]:
        """The PRs with a closing line for the issue."""
        listed = [{"number": n, "body": self.bodies[n]} for n in self.prs]
        return [self.prs[n] for n in github_files.pulls_naming(listed, issue)]


def metric_source(hub: Described, pr: int) -> GitHubMetricsSource:
    """The metrics' reader over one PR of the stand-in, with its issues' comments."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix(f"/repos/{REPOSITORY}")
        if path == "/pulls":
            first = json.loads(base_handler(request).content)[0]
            return httpx.Response(200, json=[{**first, "body": hub.bodies[pr]}])
        for number in hub.issues:
            if path == f"/issues/{number}":
                return httpx.Response(200, json={})
            if path == f"/issues/{number}/comments":
                comments = [
                    {"id": c.id, "body": c.body, "user": {"login": c.author}, "created_at": ""}
                    for c in hub.comments(number)
                ]
                return httpx.Response(200, json=comments)
        return base_handler(request)

    client = GitHubClient(token="t", repository=REPOSITORY, transport=httpx.MockTransport(handler))
    return GitHubMetricsSource(client)
