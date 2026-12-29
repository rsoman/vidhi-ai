"""The issue interview in the owner's terminal. The owner has to answer, so Claude Code opens in the
terminal, locked down like any team run.
"""

from collections.abc import Mapping
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.app_token import AppTokenError
from vidhi.adapters.claude_interactive import InteractiveClaude, claude_interactive_command
from vidhi.adapters.issue_account import open_account
from vidhi.adapters.telemetry import count_usage
from vidhi.config.env import trusted_accounts
from vidhi.config.wiring import with_agent_token
from vidhi.core.constants import AGENT_SLUG_VARIABLE, AGENT_TOKEN_VARIABLE
from vidhi.core.issue_account import IssueAccount, read_account
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.core.steps import GITHUB_LABELS, OPTIONAL_LINE_STEPS
from vidhi.services import guard_sign
from vidhi.services.interview_record import ClientFor, InterviewRun, post_interview_records
from vidhi.services.prepared_run import prepared_run
from vidhi.services.run_step import utc_now
from vidhi.services.sign_in import run_sign_in

# How the owner gives the line, shown when it is missing.
USAGE = 'harness-step issue "<rough line>" (with --short before the line for the short Q&A)'


@dataclass(frozen=True)
class InteractiveRun:
    """How and where Claude Code is opened for the interview, and whether someone can answer."""

    claude: InteractiveClaude
    interactive: bool
    folder: Path
    environ: Mapping[str, str]
    plugin_dir: Path | None = None
    client: ClientFor | None = None
    generic_dir: Path | None = None


def run_interactive_step(step: str, line: str, *, short: bool, run: InteractiveRun) -> Outcome:
    """Check that the interview can start, then open Claude Code with the owner's first line."""
    problems, project, source = _problems(step, line, run)
    signed = run_sign_in(run.environ)
    if signed.problem:
        problems.append(signed.problem)
    if problems or project is None:
        outcome = Outcome(code=2)
        outcome.warn(f"The {step} step did not start:")
        for problem in problems:
            outcome.warn(f"- {problem}")
        return outcome
    words = ["--short", line.strip()] if short else [line.strip()]
    prompt = " ".join([f"/vidhi:{step}", *(word for word in words if word)])
    model = project.model_for(step)
    command = claude_interactive_command(prompt, model=model.name, plugin_dir=run.plugin_dir)
    with prepared_run(
        project, source, step=step, model=model.name, plugin_dir=run.plugin_dir, signed=signed
    ) as ready:
        if ready.problem:
            outcome = Outcome(code=1)
            outcome.warn(ready.problem)
            return outcome
        env = ready.env
        # Only the issue step has issues of its own to record on; onboarding opens a PR, which
        # the owner reviews.
        records = step == "issue" and run.client is not None
        with (
            count_usage() if records else nullcontext() as counter,
            open_account() if records else nullcontext() as account,
        ):
            added = {**(counter.env if counter else {}), **(account.env if account else {})}
            started = utc_now()
            code = run.claude(command, {**env, **added})
            ended = utc_now()
            guarded = ready.guard_called()
            noted = read_account(account.read()) if account else IssueAccount()
    outcome = Outcome()
    if code is None:
        outcome.code = 1
        outcome.warn("Claude Code (`claude`) is not on PATH. Install it, then start again.")
    elif code != 0:
        outcome.code = 1
        outcome.warn(f"Claude Code ended with exit code {code}.")
    elif not guarded:
        outcome.code = 1
        outcome.warn(guard_sign.NOT_STARTED)
    if counter is not None and run.client is not None and code is not None:
        interview = InterviewRun(
            project,
            step,
            tuple(command),
            prompt,
            started,
            ended,
            code == 0 and guarded,
            run.generic_dir,
            counter.usage(),
            noted,
            signed.kind,
            source.get(AGENT_SLUG_VARIABLE, ""),
        )
        post_interview_records(
            interview,
            client=run.client,
            owner_token=run.environ.get("GITHUB_TOKEN") or run.environ.get("GH_TOKEN", ""),
            team_token=source[AGENT_TOKEN_VARIABLE],
            outcome=outcome,
        )
    return outcome


def _problems(
    step: str, line: str, run: InteractiveRun
) -> tuple[list[str], Project | None, dict[str, str]]:
    """Every reason the interview cannot start, listed together so they can be fixed in one go."""
    environ = run.environ
    problems: list[str] = []
    github_way = f"put the `{GITHUB_LABELS[step]}` label on an issue to run it on GitHub"
    if not line.strip() and step not in OPTIONAL_LINE_STEPS:
        problems.append(f"No rough line. Give it in quotes: {USAGE}.")
    if environ.get("GITHUB_ACTIONS"):
        problems.append(
            f"This is a GitHub workflow, where no one can answer. Run it from a terminal, or "
            f"{github_way}."
        )
    if not run.interactive:
        problems.append(
            f"No terminal: the step needs the owner's answers. Run it from a terminal, or "
            f"{github_way}."
        )
    try:
        project = load_project(run.folder)
    except ProjectConfigError as error:
        problems.append(str(error))
        return problems, None, dict(environ)
    # The records posted after the interview need to know who is believed. A wrong setting is
    # found now, not after the owner has answered every question.
    try:
        trusted_accounts(project)
    except ValueError as error:
        problems.append(str(error))
    try:
        source = with_agent_token(dict(environ), project)
    except AppTokenError as error:
        problems.append(str(error))
        return problems, project, dict(environ)
    if AGENT_TOKEN_VARIABLE not in source:
        problems.append(
            "No GitHub access for the team: set VIDHI_AGENT_KEY_FILE and VIDHI_AGENT_APP_ID to "
            "the agent App's key, as for every harness-step run (setup guide)."
        )
    return problems, project, source
