"""harness-ledger: the only way agents change the finding ledger (spec 002 AC19 to AC22).

    uv run harness-ledger show <pr>
    uv run harness-ledger add <pr> < findings.json      (reviewer, QA)
    uv run harness-ledger move <pr> <id> <status> [--reply TEXT] [--fix SHA --test PATH]
    uv run harness-ledger commands <pr>                 (applies the owner's `block R3`)

`upheld` and `dismissed` are the owner's decisions: refused when HARNESS_ROLE is set.

`add` runs every finding through the evidence check and stops the loop (label ai:stuck) when a
finding repeats a resolved one. `move` to resolved on a bug runs the regression check first.
`commands` applies the owner's `block R3` comments that have no answer yet (spec 002 AC42);
harness-step runs it before every PR step too.
"""

import argparse
import json
import os
import sys
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any, cast

from vidhi.evidence import admit
from vidhi.gitdiff import diff_text, hunks
from vidhi.github import GitHub, GitHubError
from vidhi.ledger import BLOCK_COMMAND, Finding, Ledger, LedgerError, save_ledger
from vidhi.loopstop import check_regression, matches_resolved
from vidhi.markers import read_markers
from vidhi.owner import is_approver_comment, not_approver_reason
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
    approvers: frozenset[str] = frozenset(),
) -> int:
    """Move one finding to a new status; 0 if saved, 1 if refused.

    How: upheld and dismissed need an approver (only the owner decides disputes, AC24; any of the
    project's approvers counts as the owner, spec 001 AC15; see
    _require_owner); a bug is resolved only after check_regression proves the fix with its test
    (AC20); then Ledger.move applies the allowed status moves and the result is saved.
    """
    ledger = load_ledger(github, project, pr)
    checked = False
    try:
        if status in OWNER_MOVES:
            _require_owner(github, status, role=role, approvers=approvers)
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


def apply_owner_commands(
    github: GitHub,
    project: Project,
    *,
    pr: int,
    approvers: frozenset[str],
    trusted: frozenset[str],
) -> int:
    """Act on the owner's `block R3` comments not answered yet (spec 002 AC42); 0 done, 1 refused.

    Why answered once: every harness-step runs this, so a command must not be applied or replied
    to twice. The harness's reply carries a marker naming the command's comment id, and only
    replies from trusted accounts count, so nobody can silence a command by forging an answer.

    How:
    1. collect the ids already answered: harness-command markers in trusted comments;
    2. for each comment that starts with `block <id>` and has no answer, oldest first:
       - from anyone but an approver writing themselves (the agent App, or Claude under an
         approver's login, vidhi.owner): reply that only the owner can use it, say which of the
         two it was, and change nothing;
       - from an approver: Ledger.make_blocking, which refuses a closed finding or an unknown id
         (the reply then says why, with the open ids); otherwise the finding now blocks;
    3. save the ledger once, if anything changed, then post the replies, so a failed save leaves
       every command unanswered and the next run tries again.
    """
    comments = github.comments(pr)
    answered = {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="command", project=project.id)
    }
    try:
        ledger = load_ledger(github, project, pr)
    except LedgerError as error:
        print(f"Owner commands not applied: {error}", file=sys.stderr)
        return 1
    changed = False
    replies: list[str] = []
    for comment in comments:
        match = BLOCK_COMMAND.match(comment.body)
        if match is None or comment.id in answered:
            continue
        finding_id = match.group(1)
        if not is_approver_comment(comment, approvers):
            text = (
                f"Ignored `block {finding_id}` from {comment.author} "
                f"({not_approver_reason(comment)}): only the owner can make a finding blocking."
            )
        else:
            try:
                ledger = ledger.make_blocking(finding_id, by=comment.author)
                changed = True
                text = (
                    f"{finding_id} is now blocking, raised by the owner ({comment.author}). It "
                    "goes through the loop like any blocking finding."
                )
            except LedgerError as error:
                text = f"`block {finding_id}` changed nothing: {error}"
        marker = f"<!-- harness-command v1 project={project.id} comment={comment.id} -->"
        replies.append(f"{text}\n{marker}")
    if changed:
        save_ledger(github, pr=pr, ledger=ledger, project=project.id)
    for reply in replies:
        github.create_comment(pr, reply)
    return 0


def _require_owner(
    github: GitHub, status: str, *, role: str | None, approvers: frozenset[str]
) -> None:
    """Refuse an owner-only move unless an approver makes it with their own sign-in.

    Why two checks: a team run has a role, so it is refused at once; and since an agent can try to
    drop its role, the move also needs the token to belong to the owner. A team run is not given
    the owner's token and is kept from stored sign-ins (step.minimal_env, guarded best effort by
    vidhi.guard), so the second check stops a run that lost its role, unless it also reached the
    owner's sign-in by a way the guard missed.
    """
    if role:
        raise LedgerError(f"Only the owner can move a finding to {status}, not {role}")
    try:
        signed_in = github.viewer_login()
    except GitHubError:
        signed_in = ""
    # No approvers, or a token that is not an approver's, refuses; "" is never an approver.
    if signed_in not in approvers:
        raise LedgerError(f"Only the owner can move a finding to {status}, signed in as themselves")


def changed_since(repo: Path, base: str | None) -> dict[str, list[tuple[int, int]]]:
    """Line ranges changed in each file since base (the head of the previous review), as the
    round 2 "untouched code" rule needs them (spec 002 AC16).

    How: vidhi.gitdiff resolves base first (an unknown commit or an option-looking value raises
    ValueError) and reads the diff in a fixed format; each hunk that adds lines becomes one
    (first, last) range in its file. No base means the first review: nothing to compare.
    """
    if not base:
        return {}
    changed: dict[str, list[tuple[int, int]]] = {}
    for hunk in hunks(diff_text(repo, base, "HEAD")):
        if hunk.count:
            changed.setdefault(hunk.file, []).append((hunk.start, hunk.start + hunk.count - 1))
    return changed


def main() -> None:
    """Console entry point `harness-ledger show|add|move`, used by agents during a step.

    For add, the changed lines are counted from the head of the latest review or QA run record,
    so the round 2 untouched-code rule compares against what the fixes changed since then.
    """
    from vidhi.step import approvers, client_for, trusted_accounts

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
        elif args.command == "commands":
            code = apply_owner_commands(
                github,
                project,
                pr=args.pr,
                approvers=approvers(project),
                trusted=trusted_accounts(project),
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
                approvers=approvers(project),
            )
    except (ProjectConfigError, GitHubError, ValueError) as error:
        print(error, file=sys.stderr)
        code = 1
    sys.exit(code)
