"""harness-ledger: the only way agents change the finding ledger (spec 002 AC19 to AC22).

    uv run harness-ledger show <pr>
    uv run harness-ledger add <pr> < findings.json      (reviewer, QA)
    uv run harness-ledger move <pr> <id> <status> [--reply TEXT] [--fix SHA --test PATH]

`upheld` and `dismissed` are the owner's decisions: refused when HARNESS_ROLE is set.

`add` runs every finding through the evidence check and stops the loop (label ai:stuck) when a
finding repeats a resolved one. `move` to resolved on a bug runs the regression check first.
"""

import argparse
import json
import os
import subprocess
import sys
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any, cast

from vidhi.evidence import admit
from vidhi.github import GitHub, GitHubError
from vidhi.ledger import Finding, Ledger, LedgerError, save_ledger
from vidhi.loopstop import check_regression, matches_resolved
from vidhi.project import Project, ProjectConfigError, load_project
from vidhi.runrecord import read_run_records

STUCK = "ai:stuck"
# Moves only the owner may make: deciding a dispute (spec 002 AC24). Agents run with HARNESS_ROLE.
OWNER_MOVES = frozenset({"upheld", "dismissed"})


def load_ledger(github: GitHub, project: Project, pr: int) -> Ledger:
    """This project's ledger on the PR, or an empty one if no ledger comment exists yet.

    The first comment that is this project's ledger wins; a broken one raises LedgerError.
    """
    for _, body in github.list_comments(pr):
        ledger = Ledger.from_comment(body, project=project.id)
        if ledger is not None:
            return ledger
    return Ledger()


def add_findings(
    github: GitHub,
    project: Project,
    *,
    pr: int,
    findings_json: str,
    trusted: frozenset[str],
    changed: dict[str, list[tuple[int, int]]],
) -> int:
    """Add a reviewer's or QA's findings to the ledger: 0 if saved, 1 if refused or stopped.

    Why one command: agents never edit the ledger comment, so every finding passes the same checks.

    How, for each finding in the JSON list:
    1. validate it (Finding.from_dict);
    2. take its round from the trusted run records, never from the agent's own claim;
    3. if it repeats a resolved finding, label the PR ai:stuck, say so, and stop (AC21);
    4. run the evidence check (admit), which may post it as non-blocking with the reason (AC19).
    All findings are saved together at the end, so a refusal leaves the ledger unchanged.
    """
    try:
        items: Any = json.loads(findings_json)
        if not isinstance(items, list):
            raise LedgerError("Findings must be a JSON list")
        ledger = load_ledger(github, project, pr)
        records = read_run_records(github.comments(pr), project=project.id, trusted=trusted)
        for item in cast(list[Any], items):
            if not isinstance(item, dict):
                raise LedgerError("Each finding must be a JSON object")
            finding = Finding.from_dict(cast(dict[str, Any], item))
            # The round comes from the run records, not from the agent's own claim.
            round_number = 1 + sum(1 for r in records if r.fields["step"] == finding.step)
            repeat = matches_resolved(ledger, finding)
            if repeat:
                github.add_labels(pr, [STUCK])
                github.create_comment(
                    pr, f"Loop stopped: {repeat} Owner: `/fix` for one more round."
                )
                return 1
            admitted = admit(finding, round_number=round_number, changed=changed)
            ledger = ledger.add(replace(admitted, round=round_number))
    except (json.JSONDecodeError, LedgerError, TypeError) as error:
        print(f"Ledger unchanged: {error}", file=sys.stderr)
        return 1
    save_ledger(github, pr=pr, ledger=ledger, project=project.id)
    return 0


def move_finding(
    github: GitHub,
    project: Project,
    *,
    pr: int,
    finding_id: str,
    status: str,
    reply: str,
    repo: Path | None = None,
    fix_sha: str | None = None,
    test_path: str | None = None,
    role: str | None = None,
) -> int:
    """Move one finding to a new status; 0 if saved, 1 if refused.

    How: upheld and dismissed are refused when a role is set (only the owner decides disputes,
    AC24); a bug is resolved only after check_regression proves the fix with its test (AC20); then
    Ledger.move applies the allowed status moves and the result is saved.
    """
    ledger = load_ledger(github, project, pr)
    checked = False
    try:
        if status in OWNER_MOVES and role:
            raise LedgerError(f"Only the owner can move a finding to {status}, not {role}")
        finding = ledger.get(finding_id)
        if status == "resolved" and finding.bug:
            if repo is None or fix_sha is None or test_path is None:
                raise LedgerError(f"{finding_id} is a bug: give --fix SHA and --test PATH")
            result = check_regression(repo, project, fix_sha=fix_sha, test_path=test_path)
            if not result.passed:
                raise LedgerError(result.message)
            checked = True
        ledger = ledger.move(finding_id, status, reply=reply, regression_checked=checked)
    except LedgerError as error:
        print(f"Ledger unchanged: {error}", file=sys.stderr)
        return 1
    save_ledger(github, pr=pr, ledger=ledger, project=project.id)
    return 0


def changed_since(repo: Path, base: str | None) -> dict[str, list[tuple[int, int]]]:
    """Line ranges changed in each file since base (the head of the previous review)."""
    if not base:
        return {}
    diff = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        ["git", "-C", str(repo), "diff", "--unified=0", f"{base}..HEAD"],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    changed: dict[str, list[tuple[int, int]]] = {}
    current = ""
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
        elif line.startswith("@@") and current:
            new = line.split(" ")[2].lstrip("+")
            start, _, count = new.partition(",")
            length = int(count) if count else 1
            if length:
                changed.setdefault(current, []).append((int(start), int(start) + length - 1))
    return changed


def main() -> None:
    """Console entry point `harness-ledger show|add|move`, used by agents during a step.

    For add, the changed lines are counted from the head of the latest review or QA run record,
    so the round 2 untouched-code rule compares against what the fixes changed since then.
    """
    from vidhi.step import client_for, trusted_accounts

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
    args = parser.parse_args()
    root = Path.cwd()
    try:
        project = load_project(root)
        github = client_for(project)
        if args.command == "show":
            ledger = load_ledger(github, project, args.pr)
            print(json.dumps([asdict(f) for f in ledger.findings], indent=1))
            code = 0
        elif args.command == "add":
            trusted = trusted_accounts(project)
            records = read_run_records(
                github.comments(args.pr), project=project.id, trusted=trusted
            )
            reviews = [r for r in records if r.fields["step"] in ("review", "qa")]
            base = str(reviews[-1].fields.get("head", "")) if reviews else None
            code = add_findings(
                github,
                project,
                pr=args.pr,
                findings_json=sys.stdin.read(),
                trusted=trusted,
                changed=changed_since(root, base if base != "none" else None),
            )
        else:
            code = move_finding(
                github,
                project,
                pr=args.pr,
                finding_id=args.finding_id,
                status=args.status,
                reply=args.reply,
                repo=root,
                fix_sha=args.fix,
                test_path=args.test,
                role=os.environ.get("HARNESS_ROLE"),
            )
    except (ProjectConfigError, GitHubError, ValueError) as error:
        print(error, file=sys.stderr)
        code = 1
    sys.exit(code)
