"""Adds the links a stop shows: the findings list and the run of the team."""

from dataclasses import replace

from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, PipelineGitHub
from vidhi.core.ledger import ledger_comment_id
from vidhi.core.next_step import Stop, for_pipeline
from vidhi.services.status_comment import comment_url


def message_with_links(context: PrContext[PipelineGitHub], stop: Stop, place: int) -> str:
    """The message of a stop that names problems, with the link to the findings list on that
    issue or PR and to the run, when they are known."""
    url = ""
    if stop.problems:
        try:
            found = ledger_comment_id(context.github, pr=place, project=context.project.id)
        except GitHubError:
            found = None
        url = comment_url(context, place, found) if found else ""
    return for_pipeline(replace(stop, findings_url=url, run_url=stop.run_url or context.run_url))
