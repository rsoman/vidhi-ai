"""The issue interview in the owner's terminal: the work behind `harness-step issue "<rough line>"`
(the command is vidhi.cli.step).

Every other step runs Claude Code headless on a PR or issue number (vidhi.services.run_step). The
issue step has no number yet, and its interview needs the owner's answers, so it opens Claude Code
in the owner's terminal instead, as the product owner, in the same locked-down environment as every
team run. The guard's hooks come with the plugin, so they apply as in any step. No run record is
posted while it runs: there is no issue or PR until it ends, and an interactive session reports no
usage. Afterwards a record with the cost marked unknown goes on each issue it created.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.app_token import AppTokenError
from vidhi.adapters.claude_interactive import InteractiveClaude, claude_interactive_command
from vidhi.config.wiring import with_agent_token
from vidhi.core.constants import AGENT_TOKEN_VARIABLE
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.core.steps import GITHUB_LABELS, OPTIONAL_LINE_STEPS, STEP_ROLES
from vidhi.services import plugin_check
from vidhi.services.interview_record import ClientFor, InterviewRun, post_interview_records
from vidhi.services.run_step import utc_now
from vidhi.services.team_env import team_env

# How the owner gives the line, shown when it is missing.
USAGE = 'harness-step issue "<rough line>" (with --short before the line for the short Q&A)'


@dataclass(frozen=True)
class InteractiveRun:
    """How and where Claude Code is opened for the interview, and whether anyone can answer it.

    claude runs the command in the terminal and returns its exit code (None: not installed).
    interactive is True when the step's input and output are both a terminal. folder is the
    project folder and environ the owner's environment. plugin_dir loads the vidhi plugin from a
    folder instead of the installed one. client makes a GitHub client from a token, to post the run
    record on the issues the interview created (None: no record). generic_dir is the generic rules
    folder, named in that record.
    """

    claude: InteractiveClaude
    interactive: bool
    folder: Path
    environ: Mapping[str, str]
    plugin_dir: Path | None = None
    client: ClientFor | None = None
    generic_dir: Path | None = None


def run_interactive_step(step: str, line: str, *, short: bool, run: InteractiveRun) -> Outcome:
    """Open Claude Code in the terminal for step with the owner's rough line; return the outcome.

    How:
    1. check everything that would stop the interview, all at once (_problems): a line, a
       terminal, not a GitHub workflow, the project's settings and the agent App's access. Any
       problem is printed with the others, with exit code 2, and Claude Code never starts;
    2. build the prompt `/vidhi:<step> [--short] <line>` and the command without `-p`, on the
       step's model;
    3. stop if the vidhi plugin would not load; otherwise run it in the team environment
       (team_env) as the step's role, with the agent App's token;
    4. a missing Claude Code or an exit code other than 0 fails the step with exit code 1.
    """
    problems, project, source = _problems(step, line, run)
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
    with team_env(source, project, role=STEP_ROLES[step], model=model.name) as env:
        # Never let the team work without its rules and guard.
        problem = plugin_check.plugin_problem(
            step, model=model.name, plugin_dir=run.plugin_dir, env=env
        )
        if problem:
            outcome = Outcome(code=1)
            outcome.warn(problem)
            return outcome
        started = utc_now()
        code = run.claude(command, env)
        ended = utc_now()
    outcome = Outcome()
    if code is None:
        outcome.code = 1
        outcome.warn("Claude Code (`claude`) is not on PATH. Install it, then start again.")
    elif code != 0:
        outcome.code = 1
        outcome.warn(f"Claude Code ended with exit code {code}.")
    # Only the issue step has issues of its own to record on; onboarding opens a PR, which the
    # owner reviews.
    if step == "issue" and run.client is not None and code is not None:
        interview = InterviewRun(
            project, step, tuple(command), prompt, started, ended, code == 0, run.generic_dir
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
    """Every reason the interview cannot start, the project, and the owner's environment with the
    agent App's token added.

    Why all at once: the owner fixes everything in one go instead of finding one problem per try.

    How, in the order the owner reads them:
    1. the rough line must hold more than spaces, except for a step that works with none;
    2. someone must be there to answer: GITHUB_ACTIONS is not set (nobody answers in a workflow,
       even one that has a terminal), and input and output are a terminal;
    3. the project's settings must load;
    4. with settings, the agent App's token must be there or mintable from the owner's key, since
       the issue is created under the App. Without settings the repository is unknown, so this one
       is not checked.
    """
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
