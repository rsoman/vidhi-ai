"""The run record of the issue interview in the owner's terminal.

The interview has no PR or issue until it ends, and an interactive session reports no tokens. So
the record is posted afterwards, on each issue the team opened during the interview, with the cost
marked as unknown.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from vidhi.core.github import GitHubError, Issue
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project
from vidhi.core.run_record import (
    RunDetails,
    Usage,
    format_record,
    harness_hash,
    seconds_between,
    step_rules_hash,
)
from vidhi.core.steps import STEP_ROLES
from vidhi.services.run_by import ran_by_from_sign_in


class InterviewGitHub(Protocol):
    """What the interview's record needs from GitHub."""

    def viewer_login(self) -> str:
        """The login the token signs in as."""
        ...

    def issues_opened_since(self, since: str) -> list[Issue]:
        """The issues opened at or after the time, newest first."""
        ...

    def create_comment(self, pr: int, body: str) -> int:
        """Post a comment on an issue and return its id."""
        ...


# Makes a GitHub client for the project from a token.
ClientFor = Callable[[Project, str], InterviewGitHub]


@dataclass(frozen=True)
class InterviewRun:
    """What the record says about one interview: the project and step, the command and prompt, the
    start and end times (UTC) and whether Claude Code ended well."""

    project: Project
    step: str
    command: tuple[str, ...]
    prompt: str
    started: str
    ended: str
    ended_well: bool
    generic_dir: Path | None


def post_interview_records(
    run: InterviewRun, *, client: ClientFor, owner_token: str, team_token: str, outcome: Outcome
) -> None:
    """Post the run record on every issue the team opened since the interview started.

    Who ran comes from the owner's own sign-in; the record is posted with the team's token. With no
    issue, nothing is posted and the outcome says so. A failure is only a warning: it never changes
    the interview's result.
    """
    try:
        ran_by = ran_by_from_sign_in(client(run.project, owner_token)) if owner_token else "unknown"
        team = client(run.project, team_token)
        issues = [i for i in team.issues_opened_since(run.started) if i.author.endswith("[bot]")]
    except GitHubError as error:
        outcome.warn(f"No run record was posted for the interview: {error}")
        return
    if not issues:
        outcome.say("No issue was created, so no run record was posted.")
        return
    record = _record(run, ran_by)
    for issue in issues:
        try:
            team.create_comment(issue.number, record)
        except GitHubError as error:
            outcome.warn(f"The run record was not posted on issue {issue.number}: {error}")


def _record(run: InterviewRun, ran_by: str) -> str:
    """The run record text: tokens and cost unknown, the time from start to end."""
    project, step = run.project, run.step
    model = project.model_for(step)
    details = RunDetails(
        provider="unknown",
        models=(),
        command=run.command,
        prompt=run.prompt,
        started=run.started,
        ended=run.ended,
        transcript="missing",
        model=model.name,
        model_from=model.source,
    )
    role = STEP_ROLES[step]
    return format_record(
        project,
        role=role,
        step=step,
        round_number=1,
        harness=harness_hash(project, step=step, generic_dir=run.generic_dir),
        rules=step_rules_hash(project, role=role, generic_dir=run.generic_dir),
        head="",
        usage=Usage(0, seconds_between(run.started, run.ended), 0, 0, 0, 0, 0.0, counted=False),
        outcome="ok" if run.ended_well else "error",
        details=details,
        ran_by=ran_by,
    )
