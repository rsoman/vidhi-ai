"""harness-new-tests: the engineer's own run of the check of the new tests. It posts nothing.

uv run harness-new-tests check <pr>
"""

import argparse
import subprocess
from pathlib import Path

from vidhi.adapters.git import commit_id, uncommitted_files
from vidhi.cli.output import fail, finish
from vidhi.config.env import environment
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.constants import REDO_VARIABLE
from vidhi.core.github import GitHubError
from vidhi.core.new_tests_report import NotJudged, not_committed, report
from vidhi.core.outcome import Outcome
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.replan import read_redo
from vidhi.services.new_tests import judge_new_tests

NO_BASE = "the base commit {commit} is not in this clone."


def main() -> None:
    """Run the check and print what is wrong."""
    parser = argparse.ArgumentParser(prog="harness-new-tests", description="Check the new tests.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="Run the check of the new tests.").add_argument(
        "pr", type=int
    )
    args = parser.parse_args()
    repo = Path.cwd()
    try:
        left = uncommitted_files(repo)
        if left:
            fail(not_committed(left), 1)
        text, code = _check(repo, args.pr)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        fail(f"The new tests could not be checked: {error}", 2)
    outcome = Outcome(code=code)
    outcome.say(text)
    finish(outcome)


def _check(repo: Path, pr: int) -> tuple[str, int]:
    """Judge the committed work of the PR, and give the report and exit code."""
    commit = commit_id(repo, "HEAD")[:7]
    try:
        project = load_project(repo)
        base = client_for(project).pull_request(pr).base_sha
    except (ProjectConfigError, MissingTokenError, GitHubError) as error:
        return report(commit, (NotJudged(str(error)),), (), "")
    try:
        commit_id(repo, base)
    except ValueError:
        return report(commit, (NotJudged(NO_BASE.format(commit=base[:7])),), (), "")
    verdict = judge_new_tests(repo, project, base, read_redo(environment().get(REDO_VARIABLE, "")))
    unjudged = {item.line for item in verdict.red.not_judged}
    problems = tuple(line for line in verdict.red.problems if line not in unjudged)
    coverage = "" if verdict.coverage.passed else verdict.coverage.message
    return report(commit, verdict.red.not_judged, problems, coverage)


if __name__ == "__main__":
    main()
