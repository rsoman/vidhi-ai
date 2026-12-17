"""`harness-test-guard`: fails a PR that changed frozen tests without the owner's permission.

It reads the arguments and the project settings, runs the guard in vidhi.services.test_guard and
prints its verdict.
"""

import argparse
import sys
from pathlib import Path

from vidhi.cli.output import keep_printing
from vidhi.config.env import approvers, trusted_accounts
from vidhi.config.wiring import client_for
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.services.test_guard import check_pr, check_tests


def main() -> None:
    """Console entry point `harness-test-guard` for CI.

    Exit codes: 0 passed, 1 frozen tests changed, 2 the settings are invalid or GitHub failed.
    With --pr it reads the freeze point and the owner's permission from the PR (CI); without it,
    they are given as --freeze and --allow (by hand).
    """
    parser = argparse.ArgumentParser(description="Fail if frozen tests changed.")
    parser.add_argument("--pr", type=int, help="guard this PR: freeze point and permission from it")
    parser.add_argument("--base", help="with --pr: the PR's base commit")
    parser.add_argument("--freeze", help="without --pr: commit SHA of the freeze point")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--allow", action="store_true", help="the owner allowed test changes")
    args = parser.parse_args()
    keep_printing()
    root = Path.cwd()
    try:
        project = load_project(root)
    except ProjectConfigError as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    if args.pr is not None:
        if not args.base:
            parser.error("--pr needs --base")
        try:
            context = PrContext(
                project, client_for(project), approvers(project), trusted_accounts(project)
            )
            result = check_pr(root, context, pr=args.pr, base=args.base)
        except (GitHubError, ValueError) as error:
            # GitHub unreachable or a bad agent slug: say so plainly and fail, never pass.
            print(error, file=sys.stderr)
            sys.exit(2)
    else:
        result = check_tests(root, project, freeze=args.freeze, head=args.head, allowed=args.allow)
    print(result.message)
    sys.exit(0 if result.passed else 1)
