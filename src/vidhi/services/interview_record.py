"""The run record of an interview in the terminal, posted afterwards on the issues it created. One
issue holds what the interview used; the others point to it, so it is counted once.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, cast

from vidhi.config.env import approvers, trusted_accounts
from vidhi.core.claude_sign_in import Kind
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub, GitHubError
from vidhi.core.interview_usage import InterviewUsage
from vidhi.core.issue_account import IssueAccount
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
from vidhi.services.ticket_totals import post_run_record


class InterviewGitHub(Protocol):
    """The first two things the interview's record asks of GitHub. The client it is given in real
    use can do everything the totals need too."""

    def viewer_login(self) -> str:
        """The login the token signs in as."""
        ...

    def create_comment(self, pr: int, body: str) -> int:
        """Post a comment on an issue and return its id."""
        ...


# Makes a GitHub client for the project from a token.
ClientFor = Callable[[Project, str], InterviewGitHub]


@dataclass(frozen=True)
class InterviewRun:
    """What the record says about one interview: the project and step, the command and prompt, the
    start and end times (UTC), whether Claude Code ended well, what it used and the issues it
    created."""

    project: Project
    step: str
    command: tuple[str, ...]
    prompt: str
    started: str
    ended: str
    ended_well: bool
    generic_dir: Path | None
    usage: InterviewUsage
    account: IssueAccount
    sign_in: Kind | None = None
    # The agent App's name, "" when not known.
    app_slug: str = ""


def post_interview_records(
    run: InterviewRun, *, client: ClientFor, owner_token: str, team_token: str, outcome: Outcome
) -> None:
    """Post the run record on each issue the interview knows it created, and say where the records
    went. A failure is only a warning.
    """
    if not run.account.known:
        _explain_no_issue(run, outcome)
        return
    if run.usage.problem:
        outcome.warn(f"The interview's tokens and cost are unknown: {run.usage.problem}.")
    ran_by = _who_ran(run, client, owner_token)
    posted = _post(run, client(run.project, team_token), ran_by, outcome)
    if run.account.unsure:
        outcome.warn(
            f"An issue the interview created may be without a run record: "
            f"{'; '.join(run.account.unsure)}. Look for new issues on {_issue_list(run)}."
        )
    if posted:
        outcome.say(_closing_line(run, posted))


def _explain_no_issue(run: InterviewRun, outcome: Outcome) -> None:
    """Say why nothing is posted: no issue was created, or the interview cannot tell which were."""
    problem = run.usage.problem
    if not run.account.unsure:
        if problem:
            outcome.warn(f"The interview's tokens and cost are unknown: {problem}.")
        outcome.say("No issue was created, so no run record was posted.")
        return
    reasons = [*run.account.unsure, *([problem] if problem else [])]
    outcome.warn(
        f"The interview could not tell which issues it created: {'; '.join(reasons)}. No run "
        f"record was posted and tokens and cost are unknown. Look for new issues on "
        f"{_issue_list(run)}."
    )


def _issue_list(run: InterviewRun) -> str:
    """The web address of the project's issues."""
    return f"https://github.com/{run.project.repository}/issues"


def _who_ran(run: InterviewRun, client: ClientFor, owner_token: str) -> str:
    """The owner's login, or unknown when it cannot be read."""
    if not owner_token:
        return "unknown"
    try:
        return ran_by_from_sign_in(client(run.project, owner_token))
    except GitHubError:
        return "unknown"


def _post(run: InterviewRun, team: InterviewGitHub, ran_by: str, outcome: Outcome) -> list[int]:
    """Post the records and return the issues that got one. Only the lowest holds the numbers."""
    holder = run.account.known[0]
    posted: list[int] = []
    app = {f"{run.app_slug}[bot]"} if run.app_slug else set[str]()
    trusted = trusted_accounts(run.project) | app
    context = PrContext(run.project, cast(GitHub, team), approvers(run.project), trusted)
    for number in run.account.known:
        usage_on = 0 if number == holder else holder
        try:
            post_run_record(context, number, _record(run, ran_by, usage_on=usage_on), outcome)
        except GitHubError as error:
            outcome.warn(
                f"No run record on issue {number}: {str(error).rstrip('.')}. The interview will "
                f"not post it again."
            )
            continue
        posted.append(number)
    return posted


def _closing_line(run: InterviewRun, posted: list[int]) -> str:
    """Which issues got a record and which one holds the tokens and cost."""
    holder = run.account.known[0]
    if holder not in posted:
        held = "No issue holds the tokens and cost."
    elif run.usage.problem:
        held = f"Issue {holder} holds the tokens and cost: unknown."
    else:
        held = f"Issue {holder} holds the tokens and cost."
    return f"Run records posted on issues {', '.join(map(str, posted))}. {held}"


def _record(run: InterviewRun, ran_by: str, *, usage_on: int) -> str:
    """The run record text. usage_on names the issue that holds the numbers, or 0 for this one."""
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
        sign_in=run.sign_in,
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
