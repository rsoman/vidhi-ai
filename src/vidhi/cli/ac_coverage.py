"""`harness-ac-coverage`: fails when a criterion of a spec has no tagged scenario.

    harness-ac-coverage --pr N --base SHA      (CI: the spec the PR delivers)
    harness-ac-coverage --spec specs/NNN-name.md   (by hand: one spec)

It reads the arguments and the project settings, runs the check in vidhi.services.ac_coverage and
prints the result. Exit codes: 0 passed (or not checked yet), 1 failed, 2 settings or GitHub
unusable.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from vidhi.cli.output import fail, keep_printing
from vidhi.config.env import approvers, take_workflow_approvers, trusted_accounts
from vidhi.config.wiring import client_for
from vidhi.core.ac_coverage import CoverageResult
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.services.ac_coverage import check_pr, check_spec


def main() -> None:
    """Console entry point `harness-ac-coverage`; see the module text for the arguments."""
    parser = argparse.ArgumentParser(description="Every criterion has a tagged scenario.")
    parser.add_argument("--pr", type=int, help="check this PR (CI); needs --base")
    parser.add_argument("--base", help="with --pr: the PR's base commit")
    parser.add_argument("--spec", help="without --pr: the spec file to check")
    args = parser.parse_args()
    if args.pr is not None and not args.base:
        parser.error("--pr needs --base")
    if args.pr is None and not args.spec:
        parser.error("give --pr and --base, or --spec")
    root = Path.cwd()
    try:
        project = load_project(root)
        if args.pr is not None:
            take_workflow_approvers(project)
            context = PrContext(
                project, client_for(project), approvers(project), trusted_accounts(project)
            )
            result = check_pr(root, context, pr=args.pr, base=args.base)
        else:
            result = check_spec(root, project, args.spec)
    except (ProjectConfigError, GitHubError, ValueError, subprocess.CalledProcessError) as error:
        fail(error, 2)
    _show(result)


def _show(result: CoverageResult) -> None:
    """Print the result and exit: 0 when it passed, 1 when it did not."""
    keep_printing()
    print(result.message)
    sys.exit(0 if result.passed else 1)
