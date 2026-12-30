"""harness-ledger: the only way agents change the findings list, and the owner's commands.

uv run harness-ledger show <pr>
uv run harness-ledger add <pr> < findings.json      (reviewer, QA)
uv run harness-ledger move <pr> <id> <status> [--reply TEXT] [--fix SHA --test PATH]
uv run harness-ledger move <pr> <id> proposed --harm TEXT   (a plan finding offered as a risk)
uv run harness-ledger security <pr> <id>            (lead engineer: it cannot be a risk)
uv run harness-ledger hold <pr> <id> --reply TEXT   (engineer: the owner's choice cannot be made)
uv run harness-ledger check <pr> <id> fixed|not-fixed [--fix SHA --test PATH]   (reviewer, QA)
uv run harness-ledger commands <pr>                 (applies block, /uphold, /dismiss, /defer)
uv run harness-ledger ready <pr> [--label]          (refused while a dispute is open)
"""

import argparse
import json
import sys
from pathlib import Path

from vidhi.cli.output import fail, finish
from vidhi.config.env import approvers, run_role, trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub, GitHubError
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.core.run_record import read_run_records
from vidhi.services.check_findings import check_finding
from vidhi.services.owner_commands import (
    FindingMove,
    add_findings,
    apply_owner_commands,
    changed_since,
    load_ledger,
    mark_ready,
    move_finding,
)
from vidhi.services.parts import hold_finding
from vidhi.services.risks import mark_security


def _run(args: argparse.Namespace, project: Project, github: GitHub, root: Path) -> Outcome:
    """Run the chosen command."""
    if args.command == "show":
        ledger = load_ledger(github, project, args.pr)
        outcome = Outcome()
        outcome.say(json.dumps([f.as_data() for f in ledger.findings], indent=1))
    elif args.command == "add":
        trusted = trusted_accounts(project)
        records = read_run_records(github.comments(args.pr), project=project.id, trusted=trusted)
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
    elif args.command == "check":
        outcome = check_finding(
            PrContext(project, github, approvers=approvers(project), trusted=frozenset()),
            FindingMove(args.finding_id, args.status, "", args.fix, args.test),
            pr=args.pr,
            repo=root,
            role=run_role(),
        )
    elif args.command == "security":
        context = PrContext(project, github, approvers(project), trusted=frozenset())
        outcome = mark_security(context, args.pr, args.finding_id, role=run_role())
    elif args.command == "hold":
        context = PrContext(
            project, github, approvers=frozenset(), trusted=trusted_accounts(project)
        )
        outcome = hold_finding(context, args.pr, args.finding_id, args.reply, role=run_role())
    elif args.command == "ready":
        outcome = mark_ready(github, project, pr=args.pr, label=args.label)
    else:
        # Moving a finding never reads the trusted accounts, so they are not looked up here.
        outcome = move_finding(
            PrContext(project, github, approvers=approvers(project), trusted=frozenset()),
            FindingMove(
                args.finding_id, args.status, args.reply, args.fix, args.test, harm=args.harm
            ),
            pr=args.pr,
            repo=root,
            role=run_role(),
        )
    return outcome


def main() -> None:
    """Run harness-ledger, used by agents during a step and by the owner."""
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
    move.add_argument("--harm", default="")
    move.add_argument("--fix")
    move.add_argument("--test")
    security = commands.add_parser("security")
    security.add_argument("pr", type=int)
    security.add_argument("finding_id")
    hold = commands.add_parser("hold")
    hold.add_argument("pr", type=int)
    hold.add_argument("finding_id")
    hold.add_argument("--reply", required=True)
    check = commands.add_parser("check")
    check.add_argument("pr", type=int)
    check.add_argument("finding_id")
    check.add_argument("status")
    check.add_argument("--fix")
    check.add_argument("--test")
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
        outcome = _run(args, project, github, root)
    except (ProjectConfigError, GitHubError, ValueError) as error:
        fail(error, 1)
    finish(outcome)
