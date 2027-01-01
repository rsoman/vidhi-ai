"""harness-github: the team's GitHub work, with only what a step needs.

uv run harness-github read issues/7/comments
uv run harness-github read pulls/7 --diff
uv run harness-github search "login fails"
uv run harness-github comment 7 < text.md
uv run harness-github edit-comment <comment id> < text.md
uv run harness-github review-comment 7 --path src/a.py --line 3 < text.md
uv run harness-github push
uv run harness-github open --title "Spec 7" --label owner:ai < body.md
uv run harness-github describe 7 < body.md
uv run harness-github label 7 ai:needs-human [--remove]
uv run harness-github plan-problem 7 < reason.md
uv run harness-github plan-gap 7 < gap.json
uv run harness-github suggest-rule 7 --technology python < rule.txt
"""

import argparse
import os
import sys
from pathlib import Path

from vidhi.cli.output import fail, finish
from vidhi.config.wiring import MissingTokenError, team_client
from vidhi.core.constants import AGENT_SLUG_VARIABLE
from vidhi.core.github import GitHubError, TeamGitHub
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.services import add_rule, gap, plan_problem, team_github


def _parser() -> argparse.ArgumentParser:
    """The commands and what each takes. Longer texts come on standard input."""
    parser = argparse.ArgumentParser(prog="harness-github")
    commands = parser.add_subparsers(dest="command", required=True)
    reading = commands.add_parser("read")
    reading.add_argument("path", help="such as issues/7/comments")
    reading.add_argument("--diff", action="store_true", help="a pull request's changes")
    commands.add_parser("search").add_argument("words")
    commands.add_parser("comment").add_argument("number", type=int)
    commands.add_parser("edit-comment").add_argument("comment_id", type=int)
    inline = commands.add_parser("review-comment")
    inline.add_argument("number", type=int)
    inline.add_argument("--path", required=True)
    inline.add_argument("--line", required=True, type=int)
    commands.add_parser("push")
    suggesting = commands.add_parser("suggest-rule")
    suggesting.add_argument("number", type=int)
    suggesting.add_argument("--technology", required=True)
    commands.add_parser("plan-problem").add_argument("number", type=int)
    commands.add_parser("plan-gap").add_argument("number", type=int)
    opening = commands.add_parser("open")
    opening.add_argument("--title", required=True)
    opening.add_argument("--label", action="append", default=[])
    commands.add_parser("describe").add_argument("number", type=int)
    labelling = commands.add_parser("label")
    labelling.add_argument("number", type=int)
    labelling.add_argument("name")
    labelling.add_argument("--remove", action="store_true")
    return parser


def _own_login(github: TeamGitHub) -> str:
    """The login the team posts as: the agent App's, or whoever the token belongs to."""
    slug = os.environ.get(AGENT_SLUG_VARIABLE, "")
    return f"{slug}[bot]" if slug else github.viewer_login()


def _run(args: argparse.Namespace, github: TeamGitHub, root: Path, project: Project) -> Outcome:
    """Run the chosen command."""
    match args.command:
        case "read":
            return team_github.read(github, args.path, diff=args.diff)
        case "search":
            return team_github.search(github, args.words)
        case "comment":
            return team_github.comment(github, args.number, sys.stdin.read())
        case "edit-comment":
            own = _own_login(github)
            return team_github.edit_comment(github, args.comment_id, sys.stdin.read(), own=own)
        case "review-comment":
            text = sys.stdin.read()
            return team_github.review_comment(github, args.number, args.path, args.line, text)
        case "push":
            return team_github.push(github, root)
        case "plan-problem" | "plan-gap" | "suggest-rule":
            return _tell_owner(args, github, project)
        case "open":
            return team_github.open_pull(github, root, args.title, sys.stdin.read(), args.label)
        case "describe":
            return team_github.describe(github, root, args.number, sys.stdin.read())
        case _:
            return team_github.label(github, args.number, args.name, remove=args.remove)


def _tell_owner(args: argparse.Namespace, github: TeamGitHub, project: Project) -> Outcome:
    """Run a command whose message the harness writes for the owner."""
    text = sys.stdin.read()
    if args.command == "plan-problem":
        return plan_problem.report(github, project.id, args.number, text)
    if args.command == "plan-gap":
        return gap.report(github, project.id, args.number, text)
    return add_rule.suggest_rule(project, github, args.number, args.technology, text)


def main() -> None:
    """Run harness-github, used by the team during a step."""
    args = _parser().parse_args()
    root = Path.cwd()
    try:
        project = load_project(root)
        # On GitHub the run says which repository it works in; a settings file may not differ.
        running = os.environ.get("GITHUB_REPOSITORY", "")
        if running and running.lower() != project.repository.lower():
            fail(f"The settings name {project.repository}, but this run is for {running}.", 1)
        finish(_run(args, team_client(project), root, project))
    except MissingTokenError as error:
        fail(error, 2)
    except (ProjectConfigError, GitHubError, ValueError) as error:
        fail(error, 1)
