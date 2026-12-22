"""`harness-step <step> <pr>`: runs one team step with its role and posts its run record.

`harness-step issue [--short] "<rough line>"`: the issue step takes the owner's rough line instead
of a number, and opens Claude Code in this terminal for the requirement interview.
`harness-step onboard [area]`: the onboard step takes an area (or none) and opens Claude Code in
this terminal to check an existing project's code against what is written.

It checks the arguments, finds the rules, the project and the token, and hands the real Claude
runner to vidhi.services.run_step (or vidhi.services.interactive_step for the interview), which
does the work.
"""

import sys
from pathlib import Path

from vidhi.adapters.app_token import AppTokenError
from vidhi.adapters.claude_cli import run_claude
from vidhi.adapters.claude_interactive import run_claude_interactive
from vidhi.adapters.github_issues import IssueClient
from vidhi.cli.output import fail, finish
from vidhi.config.env import approvers, environment, generic_dir, trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.steps import LINE_STEPS
from vidhi.services.interactive_step import InteractiveRun, run_interactive_step
from vidhi.services.run_by import ran_by_from_sign_in
from vidhi.services.run_step import ClaudeRun, RunPlace, run_step


def main() -> None:
    """Console entry point `harness-step <step> <pr>`. Exit 0 ok, 1 failed or stopped, 2 usage."""
    if len(sys.argv) >= 2 and sys.argv[1] in LINE_STEPS:
        _line_step(sys.argv[1], sys.argv[2:])
    if len(sys.argv) != 3 or not sys.argv[2].isdigit():
        fail(
            'Usage: harness-step <step> <pr>, harness-step issue [--short] "<rough line>", '
            "or harness-step onboard [area]",
            2,
        )
    rules_dir = generic_dir()
    if rules_dir is None:
        # Without them the agent would run without its rules and the record could not name them.
        fail("Cannot find the generic rules: set CLAUDE_PLUGIN_ROOT or VIDHI_RULES_DIR.", 2)
    try:
        project = load_project(Path.cwd())
        try:
            github = client_for(project)
        except MissingTokenError as error:
            fail(error, 2)
        outcome = run_step(
            sys.argv[1],
            int(sys.argv[2]),
            PrContext(project, github, approvers(project), trusted_accounts(project)),
            ClaudeRun(
                run_claude,
                generic_dir=rules_dir,
                repo=Path.cwd(),
                place=RunPlace(ran_by=ran_by_from_sign_in(github)),
            ),
        )
    except (ProjectConfigError, GitHubError, AppTokenError, ValueError) as error:
        fail(error, 1)
    finish(outcome)


def _line_step(step: str, words: list[str]) -> None:
    """Run a step that takes a rough line or an area in this terminal, then exit.

    How: a first word `--short` asks for the short Q&A; the other words, joined by spaces, are the
    line, so it works with or without quotes. Someone can answer only when both input and output
    are a terminal. The service checks everything else and reports every problem at once.
    """
    short = words[:1] == ["--short"]
    line = " ".join(words[1:] if short else words)
    terminal = sys.stdin.isatty() and sys.stdout.isatty()
    outcome = run_interactive_step(
        step,
        line,
        short=short,
        run=InteractiveRun(
            run_claude_interactive,
            interactive=terminal,
            folder=Path.cwd(),
            environ=environment(),
            client=lambda project, token: IssueClient(token=token, repository=project.repository),
            generic_dir=generic_dir(),
        ),
    )
    finish(outcome)
