"""`harness-test-guard`: fails a PR that changed frozen tests without the owner's permission.

It reads the arguments and the project settings, runs the guard in vidhi.services.test_guard and
prints its verdict.

    harness-test-guard --pr N --base SHA            guard a PR (CI)
    harness-test-guard rerun --pr N --comment ID    run the guard again after an allow comment
"""

import argparse
import sys
from pathlib import Path

from vidhi.adapters.github_pipeline import PipelineClient
from vidhi.cli.output import fail, finish, keep_printing
from vidhi.config.env import approvers, environment, set_default, trusted_accounts
from vidhi.config.wiring import client_for
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.services.test_guard import check_pr, check_tests, rerun_for_comment


def main() -> None:
    """Console entry point `harness-test-guard` for CI.

    Exit codes: 0 passed, 1 frozen tests changed, 2 the settings are invalid or GitHub failed.
    With --pr it reads the freeze point and the owner's permission from the PR (CI); without it,
    they are given as --freeze and --allow (by hand). `rerun` is handed to _rerun.
    """
    if sys.argv[1:2] == ["rerun"]:
        _rerun(sys.argv[2:])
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


def _rerun(argv: list[str]) -> None:
    """`harness-test-guard rerun`: run by the pipeline workflow on an allow comment.

    Two tokens, because each can do only half: the agent App's (GH_TOKEN) reads the PR and the
    comment and may post on the PR; the workflow's own (VIDHI_DISPATCH_TOKEN) may re-run a
    workflow. Exit 0 when the re-run was asked for or nothing had to run, 1 when GitHub or the
    settings failed, 2 for a usage problem.
    """
    parser = argparse.ArgumentParser(prog="harness-test-guard rerun")
    parser.add_argument("--pr", type=int, required=True, help="the PR the comment is on")
    parser.add_argument("--comment", type=int, required=True, help="the comment's id")
    parser.add_argument("--action", default="created", help="the comment event's action")
    args = parser.parse_args(argv)
    keep_printing()
    env = environment()
    repository = env.get("GITHUB_REPOSITORY", "")
    token, workflow_token = env.get("GH_TOKEN", ""), env.get("VIDHI_DISPATCH_TOKEN", "")
    if not (repository and token and workflow_token):
        fail("Set GITHUB_REPOSITORY, GH_TOKEN and VIDHI_DISPATCH_TOKEN.", 2)
    try:
        project = load_project(Path.cwd())
        # The workflow hands the approvers over as HARNESS_OWNER; the settings may name another.
        set_default(project.owner_variable, env.get("HARNESS_OWNER", ""))
        outcome = rerun_for_comment(
            PipelineClient(token=token, repository=repository),
            PipelineClient(token=workflow_token, repository=repository),
            approvers(project),
            pr=args.pr,
            comment_id=args.comment,
            action=args.action,
        )
    except (ProjectConfigError, GitHubError, ValueError) as error:
        fail(error, 1)
    finish(outcome)
