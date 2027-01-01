"""harness-add-rule: act on an approver's /add-rule comment, run by step.yml.

harness-add-rule --number 7 --comment 123456
"""

import argparse
from pathlib import Path

from vidhi.cli.output import fail, finish
from vidhi.config.env import approvers, generic_dir, take_workflow_approvers, trusted_accounts
from vidhi.config.wiring import MissingTokenError, rule_client
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.services.add_rule import add_rule


def main() -> None:
    """Console entry point `harness-add-rule`. Exit 0 ok, 1 failed, 2 usage."""
    parser = argparse.ArgumentParser(prog="harness-add-rule")
    parser.add_argument("--number", required=True, type=int)
    parser.add_argument("--comment", required=True, type=int)
    args = parser.parse_args()
    rules = generic_dir()
    if rules is None:
        fail("Cannot find the generic rules: set VIDHI_RULES_DIR.", 1)
    try:
        project = load_project(Path.cwd())
        take_workflow_approvers(project)
        github = rule_client(project)
        context = PrContext(project, github, approvers(project), trusted_accounts(project))
        comment = github.comment(args.comment)
        finish(add_rule(context, args.number, comment, generic_dir=rules))
    except MissingTokenError as error:
        fail(error, 2)
    except (ProjectConfigError, GitHubError, ValueError) as error:
        fail(error, 1)
