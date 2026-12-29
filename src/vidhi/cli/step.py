"""harness-step: runs one team step and posts its run record.

harness-step <step> <pr>
harness-step issue [--short] "<rough line>"   (opens Claude Code in this terminal)
harness-step onboard [area]                   (opens Claude Code in this terminal)
"""

import sys
from pathlib import Path

from vidhi.adapters.app_token import AppTokenError
from vidhi.adapters.claude_cli import run_claude
from vidhi.adapters.claude_interactive import run_claude_interactive
from vidhi.adapters.github_issues import IssueClient
from vidhi.cli.output import fail, finish
from vidhi.config.env import approvers, environment, generic_dir, plugin_folder, trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.steps import LINE_STEPS
from vidhi.services.interactive_step import InteractiveRun, run_interactive_step
from vidhi.services.run_by import ran_by_from_sign_in
from vidhi.services.run_step import ClaudeRun, RunPlace, run_step
from vidhi.services.tell_owner import tell_owner


def main() -> None:
    """Console entry point `harness-step <step> <pr>`. Exit 0 ok, 1 failed or stopped, 2 usage."""
    if environment().get("GITHUB_ACTIONS") == "true":
        # Claude is started plainly here, which only your own computer may do.
        fail("harness-step is for your own computer. On GitHub the pipeline runs the steps.", 2)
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
        step, number = sys.argv[1], int(sys.argv[2])
        context = PrContext(project, github, approvers(project), trusted_accounts(project))
        outcome = run_step(
            step,
            number,
            context,
            ClaudeRun(
                run_claude,
                generic_dir=rules_dir,
                repo=Path.cwd(),
                plugin_dir=plugin_folder(),
                place=RunPlace(ran_by=ran_by_from_sign_in(github)),
            ),
        )
        tell_owner(context, step, number, outcome)
    except (ProjectConfigError, GitHubError, AppTokenError, ValueError) as error:
        fail(error, 1)
    finish(outcome)


def _line_step(step: str, words: list[str]) -> None:
    """Run a step that takes a line or area of text in this terminal."""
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
            plugin_dir=plugin_folder(),
            client=lambda project, token: IssueClient(token=token, repository=project.repository),
            generic_dir=generic_dir(),
        ),
    )
    finish(outcome)
