"""harness-questions: the only way the team asks the owner numbered questions.

harness-questions ask <issue or pr> --step spec|plan|interview < questions.json
harness-questions answered <issue or pr> <number> [<number> ...]

questions.json is a list, or {"questions": [...], "details": "..."}. One question:
{"question", "recommended", "why", "problem", "example",
 "choices": [{"answer", "get", "cost"}, ...]}. A design choice of the plan step has "options"
instead of choices. An empty list asks only the open questions again.
"""

import argparse
import sys
from pathlib import Path

from vidhi.cli.output import fail, finish
from vidhi.config.env import approvers, trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.questions import ASKING_STEPS
from vidhi.services.questions import answered, ask


def main() -> None:
    """Run harness-questions, used by the team during a step."""
    parser = argparse.ArgumentParser(prog="harness-questions")
    commands = parser.add_subparsers(dest="command", required=True)
    asking = commands.add_parser("ask")
    asking.add_argument("target", type=int, help="the issue or PR")
    asking.add_argument("--step", required=True, choices=ASKING_STEPS)
    done = commands.add_parser("answered")
    done.add_argument("target", type=int, help="the issue or PR")
    done.add_argument("numbers", type=int, nargs="+")
    args = parser.parse_args()
    try:
        project = load_project(Path.cwd())
        github = client_for(project)
        context = PrContext(project, github, approvers(project), trusted_accounts(project))
        if args.command == "ask":
            outcome = ask(context, args.target, step=args.step, text=sys.stdin.read())
        else:
            outcome = answered(context, args.target, args.numbers)
    except MissingTokenError as error:
        fail(error, 2)
    except (ProjectConfigError, GitHubError, ValueError) as error:
        fail(error, 1)
    finish(outcome)
