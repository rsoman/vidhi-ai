"""harness-explanations: the engineer's own run of the check of explanations. It posts nothing.

uv run harness-explanations check <pr>
"""

import argparse
import subprocess
from pathlib import Path

from vidhi.adapters.git import commit_id, uncommitted_files
from vidhi.cli.output import fail, finish
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.github import GitHubError
from vidhi.core.new_tests_report import not_committed
from vidhi.core.outcome import Outcome
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.services.explanations import ALL_EXPLAINED, shortened, unexplained_in_checkout

CANNOT_READ = (ProjectConfigError, MissingTokenError, GitHubError)
COULD_NOT = "The explanations could not be checked: {reason}"


def main() -> None:
    """Run the check and print what has no explanation."""
    parser = argparse.ArgumentParser(
        prog="harness-explanations", description="Check the explanations in the code."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="Name code with no explanation.").add_argument("pr", type=int)
    args = parser.parse_args()
    repo = Path.cwd()
    try:
        left = uncommitted_files(repo)
        if left:
            fail(not_committed(left), 1)
        text, code = _check(repo, args.pr)
    except (OSError, ValueError, subprocess.CalledProcessError, *CANNOT_READ) as error:
        fail(COULD_NOT.format(reason=error), 2)
    outcome = Outcome(code=code)
    outcome.say(text)
    finish(outcome)


def _check(repo: Path, pr: int) -> tuple[str, int]:
    """The committed work of the PR judged, as the text to print and the exit code."""
    github = client_for(load_project(repo))
    base = github.pull_request(pr).base_sha
    try:
        commit_id(repo, base)
    except ValueError:
        return COULD_NOT.format(reason=f"the base commit {base[:7]} is not in this clone."), 2
    found = unexplained_in_checkout(github, pr, repo)
    lines = [*(shortened(found.missing) or [ALL_EXPLAINED]), *shortened(found.unread)]
    return "\n".join(lines), 1 if found.missing else 0


if __name__ == "__main__":
    main()
