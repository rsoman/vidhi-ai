"""The GitHub client the architecture review uses: the issue client, under the review's own name."""

from vidhi.adapters.github_issues import IssueClient


class ArchitectureClient(IssueClient):
    """IssueClient, as the architecture review's commands create it."""
