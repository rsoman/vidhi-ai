"""`harness-ledger`: the only way agents change the finding ledger, and the owner's ledger commands.

    uv run harness-ledger show <pr>
    uv run harness-ledger add <pr> < findings.json      (reviewer, QA)
    uv run harness-ledger move <pr> <id> <status> [--reply TEXT] [--fix SHA --test PATH]
    uv run harness-ledger commands <pr>                 (applies `block R3`, `/uphold`, `/dismiss`)
    uv run harness-ledger ready <pr> [--label]          (refused while a dispute is open)

It reads the arguments, the project settings and the token; the work itself is in
vidhi.services.owner_commands.
"""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from vidhi.cli.output import fail, finish
from vidhi.config.env import approvers, run_role, trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.outcome import Outcome
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.run_record import read_run_records
from vidhi.services.owner_commands import (
    FindingMove,
    add_findings,
    apply_owner_commands,
    changed_since,
    load_ledger,
    mark_ready,
    move_finding,
)


def main() -> None:
    """Console entry point `harness-ledger show|add|move|commands|ready`, used by agents during a
    step and by the owner.

    For add, the changed lines are counted from the head of the latest review or QA run record,
    so the round 2 untouched-code rule compares against what the fixes changed since then.
    """
    parser = argparse.ArgumentParser(prog="harness-ledger")
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("show")
    show.add_argument("pr", type=int)
    add = commands.add_parser("add")
    add.add_argument("pr", type=int)
    move = commands.add_parser("move")
    move.add_argument("pr", type=int)
    move.add_argument("finding_id")
    move.add_argument("status")
    move.add_argument("--reply", default="")
    move.add_argument("--fix")
    move.add_argument("--test")
    owner_commands = commands.add_parser("commands")
    owner_commands.add_argument("pr", type=int)
    ready = commands.add_parser("ready")
    ready.add_argument("pr", type=int)
    ready.add_argument("--label", action="store_true")
    args = parser.parse_args()
    root = Path.cwd()
    try:
        project = load_project(root)
        try:
            github = client_for(project)
        except MissingTokenError as error:
            fail(error, 2)
        if args.command == "show":
            ledger = load_ledger(github, project, args.pr)
            outcome = Outcome()
            outcome.say(json.dumps([asdict(f) for f in ledger.findings], indent=1))
        elif args.command == "add":
            trusted = trusted_accounts(project)
            records = read_run_records(
                github.comments(args.pr), project=project.id, trusted=trusted
            )
            reviews = [r for r in records if r.fields["step"] in ("review", "qa")]
            base = str(reviews[-1].fields.get("head", "")) if reviews else None
            # Adding findings never reads the approvers, so they are not looked up here.
            outcome = add_findings(
                PrContext(project, github, approvers=frozenset(), trusted=trusted),
                pr=args.pr,
                findings_json=sys.stdin.read(),
                changed=changed_since(root, base if base != "none" else None),
            )
        elif args.command == "commands":
            context = PrContext(project, github, approvers(project), trusted_accounts(project))
            outcome = apply_owner_commands(context, pr=args.pr)
        elif args.command == "ready":
            outcome = mark_ready(github, project, pr=args.pr, label=args.label)
        else:
            # Moving a finding never reads the trusted accounts, so they are not looked up here.
            outcome = move_finding(
                PrContext(project, github, approvers=approvers(project), trusted=frozenset()),
                FindingMove(args.finding_id, args.status, args.reply, args.fix, args.test),
                pr=args.pr,
                repo=root,
                role=run_role(),
            )
    except (ProjectConfigError, GitHubError, ValueError) as error:
        fail(error, 1)
    finish(outcome)
