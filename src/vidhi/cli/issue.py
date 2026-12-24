"""harness-issue: the command the team creates its issues with.

harness-issue create --title T [--label L]... [--milestone N]   (the body on standard input)
"""

import argparse
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TextIO

from vidhi.adapters.github_issues import IssueClient
from vidhi.cli.output import finish
from vidhi.config.env import environment
from vidhi.core.github import GitHubError
from vidhi.core.issue_account import ACCOUNT_VARIABLE, BY_COMMAND_VARIABLE
from vidhi.core.issue_shape import shape_problems
from vidhi.core.outcome import Outcome
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.services.create_issue import ClientFor, NewIssue, create_issue


def run_issue(
    argv: Sequence[str],
    *,
    stdin: TextIO,
    environ: Mapping[str, str],
    folder: Path,
    client: ClientFor,
) -> Outcome:
    """Create the issue the words ask for and say what happened."""
    try:
        args = _parser().parse_args(list(argv))
    except SystemExit as ended:
        # Asking for help also ends here, with nothing wrong.
        if not ended.code:
            return Outcome()
        return _not_created("the command could not be read (see above).")
    account = environ.get(ACCOUNT_VARIABLE, "")
    token = environ.get("GH_TOKEN") or environ.get("GITHUB_TOKEN", "")
    if not account and not environ.get(BY_COMMAND_VARIABLE):
        return _not_created("this command works only inside `harness-step issue` or an onboarding.")
    if not args.title.strip():
        return _not_created("give it a title with --title.")
    if not token:
        return _not_created("no GitHub token is set (GH_TOKEN).")
    try:
        project = load_project(folder)
    except ProjectConfigError as error:
        return _not_created(str(error))
    issue = NewIssue(args.title.strip(), stdin.read(), args.label, args.milestone)
    shape = shape_problems(issue.body)
    if shape:
        return _not_created(f"The draft is not ready: {'; '.join(shape)}.")
    outcome = Outcome()
    try:
        number = create_issue(client(project, token), Path(account) if account else None, issue)
    except (GitHubError, ValueError, KeyError) as error:
        outcome.code = 1
        outcome.warn(
            f"No issue number came back: {error}. The issue may or may not exist: check the "
            f"issue list before trying again."
        )
        return outcome
    outcome.say(f"Created issue {number}: https://github.com/{project.repository}/issues/{number}")
    return outcome


def _parser() -> argparse.ArgumentParser:
    """The words the command accepts."""
    parser = argparse.ArgumentParser(prog="harness-issue")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="Open an issue; the body is on standard input.")
    create.add_argument("--title", required=True)
    create.add_argument("--label", action="append", default=[])
    create.add_argument("--milestone", type=int)
    return parser


def _not_created(reason: str) -> Outcome:
    """The answer when nothing was sent to GitHub."""
    outcome = Outcome(code=2)
    outcome.warn(f"The issue was not created: {reason}")
    return outcome


def main() -> None:
    """Run harness-issue on this computer."""
    # Windows would otherwise read the body in its own character set.
    reconfigure = getattr(sys.stdin, "reconfigure", None)
    if reconfigure:
        reconfigure(encoding="utf-8")
    outcome = run_issue(
        sys.argv[1:],
        stdin=sys.stdin,
        environ=environment(),
        folder=Path.cwd(),
        client=lambda project, token: IssueClient(token=token, repository=project.repository),
    )
    finish(outcome)


if __name__ == "__main__":
    main()
