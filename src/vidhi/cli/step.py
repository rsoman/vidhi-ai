"""`harness-step <step> <pr>`: runs one team step with its role and posts its run record.

It checks the arguments, finds the rules, the project and the token, and hands the real Claude
runner to vidhi.services.run_step, which does the work.
"""

import sys
from pathlib import Path

from vidhi.adapters.app_token import AppTokenError
from vidhi.adapters.claude_cli import run_claude
from vidhi.cli.output import fail, finish
from vidhi.config.env import approvers, generic_dir, trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.services.interactive_step import run_interactive_step  # noqa: F401
from vidhi.services.run_step import ClaudeRun, run_step


def main() -> None:
    """Console entry point `harness-step <step> <pr>`. Exit 0 ok, 1 failed or stopped, 2 usage."""
    if len(sys.argv) != 3 or not sys.argv[2].isdigit():
        fail("Usage: harness-step <step> <pr>", 2)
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
            ClaudeRun(run_claude, generic_dir=rules_dir, repo=Path.cwd()),
        )
    except (ProjectConfigError, GitHubError, AppTokenError, ValueError) as error:
        fail(error, 1)
    finish(outcome)
