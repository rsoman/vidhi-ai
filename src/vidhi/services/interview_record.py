"""The run record of an interview in the terminal, posted afterwards on the issues it opened. One
issue holds what the interview used; the others point to it, so it is counted once.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from vidhi.core.github import GitHubError, Issue
from vidhi.core.interview_usage import InterviewUsage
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
    start and end times (UTC), whether Claude Code ended well and what it used."""

    project: Project
    step: str
    command: tuple[str, ...]
    prompt: str
    started: str
    ended: str
    ended_well: bool
    generic_dir: Path | None
    usage: InterviewUsage


def post_interview_records(
    run: InterviewRun, *, client: ClientFor, owner_token: str, team_token: str, outcome: Outcome
) -> None:
    """Post the run record on each issue opened by the interview. A failure is only a warning."""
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
    # The lowest issue holds the numbers. If its record cannot be posted, the next one does.
    holder = 0
    for issue in sorted(issues, key=lambda issue: issue.number):
        try:
            team.create_comment(issue.number, _record(run, ran_by, usage_on=holder))
        except GitHubError as error:
            outcome.warn(f"The run record was not posted on issue {issue.number}: {error}")
            continue
        holder = holder or issue.number


def _record(run: InterviewRun, ran_by: str, *, usage_on: int) -> str:
    """The run record text. usage_on names the issue that already holds the numbers, or 0."""
    project, step = run.project, run.step
    model = project.model_for(step)
    details = RunDetails(
        provider="unknown",
        models=run.usage.models,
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
        usage=_usage(run, usage_on),
        outcome="ok" if run.ended_well else "error",
        details=details,
        ran_by=ran_by,
    )


def _usage(run: InterviewRun, usage_on: int) -> Usage:
    """The time and, when this record holds them, the tokens and cost. Turns are not counted."""
    used = run.usage
    return Usage(
        turns=None,
        duration_s=seconds_between(run.started, run.ended),
        input=used.input,
        output=used.output,
        cache_read=used.cache_read,
        cache_write=used.cache_write,
        est_usd=used.est_usd,
        counted=not used.problem,
        usage_on=usage_on,
    )
