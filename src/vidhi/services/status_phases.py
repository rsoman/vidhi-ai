"""The phase lines of a status comment, read from the PR the status is about."""

from vidhi.core.constants import READY_TO_MERGE_LABEL
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError, PipelineGitHub
from vidhi.core.ledger import LedgerError
from vidhi.core.phases import phase_lines
from vidhi.core.pipeline_state import PrState
from vidhi.services.pipeline_plan import read_state


def phase_text(
    context: PrContext[PipelineGitHub],
    number: int,
    pr: int | None,
    *,
    running: str = "",
    waiting: bool = False,
) -> str:
    """The phase lines for a ticket, one bullet each. A phase that cannot be read is named with
    the reason, and nothing is guessed."""
    github = context.github
    issue = github.issue(number)
    request = github.pull_request(pr) if pr else None
    labels = (*issue.labels, *(request.labels if request else ()))
    bug = "bug" in labels
    if request is None:
        lines = phase_lines(PrState(spec_approved=False, head="", bug=bug), running=running)
    else:
        try:
            state = read_state(context, issue, request)
        except (GitHubError, LedgerError) as error:
            return _not_known(bug, str(error))
        ready = READY_TO_MERGE_LABEL in labels
        lines = phase_lines(state, running=running, waiting=waiting, ready=ready)
    return "\n".join(f"- {line}" for line in lines)


def _not_known(bug: bool, reason: str) -> str:
    """The line for phases that could not be read."""
    names = "Tests, Code" if bug else "Spec, Plan, Tests, Code"
    return f"- Not known: {names}, because {reason}."
