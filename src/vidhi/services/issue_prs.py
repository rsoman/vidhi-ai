"""The PRs that close an issue, split into the issue's own and those shared with a lower one. A
shared PR is worked on under the lower issue, so nothing else is started for this one."""

from dataclasses import dataclass

from vidhi.core.constants import PIPELINE_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub, PipelineGitHub, PullRequest
from vidhi.core.next_step import Stop, for_pipeline


@dataclass(frozen=True)
class IssuePrs:
    """The PRs of this repository that close one issue. A fork's PR is never the team's."""

    issue: int
    own: tuple[PullRequest, ...] = ()
    # Each shared PR with the issue it belongs to.
    shared: tuple[tuple[PullRequest, int], ...] = ()

    @property
    def open_own(self) -> PullRequest | None:
        """The issue's open PR, if it has one."""
        return next((pr for pr in self.own if pr.state == "open"), None)

    def stop(self) -> Stop | None:
        """Why nothing may be started for the issue, or None."""
        if self.open_own:
            return None
        for pr, owner in self.shared:
            if pr.state == "open":
                action = (
                    f"Change the description of PR #{pr.number} so that it closes only one of them."
                )
                why = (
                    f"PR #{pr.number} is worked on under #{owner}, the lowest issue it closes, so "
                    f"nothing is started for #{self.issue}."
                )
                return Stop((action,), why)
        return None


def issue_prs(github: GitHub, issue: int) -> IssuePrs:
    """Read which PRs close the issue and which of them belong to it."""
    own: list[PullRequest] = []
    shared: list[tuple[PullRequest, int]] = []
    for pr in github.pulls_closing(issue):
        if pr.head_repo != pr.base_repo:
            continue
        owner = github.issue_closed_by(pr.number)
        if owner is None or owner == issue:
            own.append(pr)
        else:
            shared.append((pr, owner))
    return IssuePrs(issue, tuple(own), tuple(shared))


def hand_back(context: PrContext[PipelineGitHub], number: int) -> None:
    """Take the pipeline's label off the issue's PRs, so the automatic review covers them again.
    A PR the pipeline is working on for another issue keeps it."""
    for pr in context.github.pulls_closing(number):
        if pr.head_repo == pr.base_repo and not _others_work(context, pr.number, number):
            context.github.remove_label(pr.number, PIPELINE_LABEL)


def _others_work(context: PrContext[PipelineGitHub], pr: int, number: int) -> bool:
    """Whether the PR belongs to another issue that the pipeline is working on."""
    owner = context.github.issue_closed_by(pr)
    if owner is None or owner == number:
        return False
    return PIPELINE_LABEL in context.github.issue(owner).labels


def moved_message(context: PrContext[PipelineGitHub], pr: int) -> str:
    """For a PR that belongs to an issue the pipeline does not run: why the pipeline's own issue,
    which the PR also closes, cannot go on. "" when there is no such issue."""
    github = context.github
    for number in github.issues_closed(pr)[1:]:
        issue = github.issue(number)
        if issue.state == "open" and PIPELINE_LABEL in issue.labels:
            stop = issue_prs(github, number).stop()
            if stop:
                return for_pipeline(stop)
    return ""
