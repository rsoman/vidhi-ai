"""harness-ledger: the only way agents change the finding ledger (spec 002 AC19 to AC22).

    uv run harness-ledger show <pr>
    uv run harness-ledger add <pr> < findings.json      (reviewer, QA)
    uv run harness-ledger move <pr> <id> <status> [--reply TEXT] [--fix SHA --test PATH]
    uv run harness-ledger commands <pr>                 (applies `block R3`, `/uphold`, `/dismiss`)
    uv run harness-ledger ready <pr> [--label]          (refused while a dispute is open)

`upheld` and `dismissed` are the owner's decisions: refused when HARNESS_ROLE is set.

`add` runs every finding through the evidence check and stops the loop (label ai:stuck) when a
finding repeats a resolved one. `move` to resolved on a bug runs the regression check first.
`commands` applies the owner's `block R3`, `/uphold R3` and `/dismiss R3` comments that have no
answer yet (spec 002 AC42, spec 006); harness-step runs it before every PR step too. `ready` marks
the PR ready, and with --label adds ai:ready-to-merge, only while no dispute is open (spec 006
AC12).
"""

import argparse
import json
import os
import sys
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.git import diff_text, hunks
from vidhi.config.env import approvers, trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.evidence import admit
from vidhi.core.github import Comment, GitHub, GitHubError
from vidhi.core.ledger import (
    BLOCK_COMMAND,
    Finding,
    Ledger,
    LedgerError,
    Ruling,
    parse_ruling,
    save_ledger,
)
from vidhi.core.markers import read_markers
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.core.run_record import read_run_records
from vidhi.services.fix_loop import check_regression, matches_resolved

STUCK = "ai:stuck"
# The label that shows a PR has a dispute waiting on the owner (spec 002 AC18, spec 006 AC12).
DISPUTED = "ai:disputed"
# The label the owner's /vidhi:run adds when the PR is ready to merge (spec 002 AC27).
READY_TO_MERGE = "ai:ready-to-merge"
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
    (AC20); then Ledger.move applies the allowed status moves, the result is saved and the
    ai:disputed label follows it (sync_disputed_label).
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
    # A dispute opened or settled here shows on the PR the same way as by comment (spec 006 AC12).
    sync_disputed_label(github, pr, ledger)
    return 0


def apply_owner_commands(
    github: GitHub,
    project: Project,
    *,
    pr: int,
    approvers: frozenset[str],
    trusted: frozenset[str],
) -> int:
    """Act on the owner's commands not answered yet: `block R3` (spec 002 AC42) and the rulings
    `/uphold R3`, `/dismiss R3` (spec 006). 0 done, 1 when nothing could be applied.

    Why answered once: every harness-step runs this, so a command must not be applied or replied
    to twice. The harness's reply carries a marker naming the command's comment id, and only
    replies from trusted accounts count, so nobody can silence a command by forging an answer.
    Why all at once: the rulings waiting when a step runs are applied together, before its gates,
    so one fix round covers them all (spec 006 AC6, AC15).

    How:
    1. read the comments and the ledger; a failure stops here with a message, nothing applied
       (spec 006 AC13);
    2. collect the ids already answered: harness-command markers in trusted comments;
    3. find, for each finding id, the newest waiting ruling from an approver (_latest_rulings), so
       an older one is replaced instead of applied (spec 006 AC11);
    4. for each unanswered command, oldest first, build its reply and apply it to the ledger in
       memory: `block <id>` through _block_reply, a ruling through _ruling_reply;
    5. save the ledger once, if anything changed; a save GitHub refuses stops here with a message
       and posts nothing, so every command stays unanswered and the next run tries again (AC13);
    6. post the replies, then bring the ai:disputed label in line with the ledger
       (sync_disputed_label, AC12).
    """
    try:
        comments = github.comments(pr)
        ledger = load_ledger(github, project, pr)
    except (LedgerError, GitHubError) as error:
        print(f"Owner commands not applied: {error}", file=sys.stderr)
        return 1
    answered = {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="command", project=project.id)
    }
    waiting = [comment for comment in comments if comment.id not in answered]
    latest = _latest_rulings(waiting, approvers)
    before = ledger
    replies: list[str] = []
    for comment in waiting:
        block = BLOCK_COMMAND.match(comment.body)
        ruling = parse_ruling(comment.body)
        if block is not None:
            ledger, text = _block_reply(ledger, comment, block.group(1), approvers)
        elif ruling is not None:
            ledger, text = _ruling_reply(ledger, comment, ruling, approvers, latest)
        else:
            continue
        marker = f"<!-- harness-command v1 project={project.id} comment={comment.id} -->"
        replies.append(f"{text}\n{marker}")
    if ledger != before:
        try:
            save_ledger(github, pr=pr, ledger=ledger, project=project.id)
        except GitHubError as error:
            print(
                f"Owner commands not applied: could not save the findings record: {error}",
                file=sys.stderr,
            )
            return 1
    for reply in replies:
        github.create_comment(pr, reply)
    sync_disputed_label(github, pr, ledger)
    return 0


def _latest_rulings(comments: list[Comment], approvers: frozenset[str]) -> dict[str, int]:
    """For each finding id, the comment id of the newest waiting ruling an approver wrote.

    Why: when the owner changes their mind before the next step runs, the latest ruling wins and
    the older ones are only answered (spec 006 AC11). Rulings from anyone else never win, so they
    cannot replace an approver's.

    How: walk the comments oldest first; each approver ruling overwrites the entry of every id it
    names, so the last one seen stays.
    """
    latest: dict[str, int] = {}
    for comment in comments:
        ruling = parse_ruling(comment.body)
        if ruling is not None and is_approver_comment(comment, approvers):
            for finding_id in ruling.ids:
                latest[finding_id] = comment.id
    return latest


def _block_reply(
    ledger: Ledger, comment: Comment, finding_id: str, approvers: frozenset[str]
) -> tuple[Ledger, str]:
    """The ledger after one `block <id>` comment, and the reply to it (spec 002 AC42).

    From anyone but an approver writing themselves (the agent App, or Claude under an approver's
    login, vidhi.core.owner) it changes nothing and says which of the two it was. From an approver,
    Ledger.make_blocking either makes the finding blocking or refuses (a closed finding, an
    unknown id) with the reason, which the reply repeats.
    """
    if not is_approver_comment(comment, approvers):
        return ledger, (
            f"Ignored `block {finding_id}` from {comment.author} "
            f"({not_approver_reason(comment)}): only the owner can make a finding blocking."
        )
    try:
        ledger = ledger.make_blocking(finding_id, by=comment.author)
    except LedgerError as error:
        return ledger, f"`block {finding_id}` changed nothing: {error}"
    return ledger, (
        f"{finding_id} is now blocking, raised by the owner ({comment.author}). It "
        "goes through the loop like any blocking finding."
    )


def _ruling_reply(
    ledger: Ledger,
    comment: Comment,
    ruling: Ruling,
    approvers: frozenset[str],
    latest: dict[str, int],
) -> tuple[Ledger, str]:
    """The ledger after one `/uphold` or `/dismiss` comment, and the reply to it (spec 006).

    How:
    1. from anyone but an approver writing themselves: nothing changes, and the reply says why
       and that only an approver can rule (AC5);
    2. no id named: the reply shows how to write one;
    3. otherwise one line per id, each on its own (AC4, AC7):
       - a newer waiting ruling names the same id: "replaced", naming that comment (AC11);
       - an id the PR does not have: the open disputed ids (AC9);
       - Ledger.rule refuses a finding that is not disputed with its status and the pointer to
         a new issue (AC8);
       - otherwise the change, old status and new, and the reason goes in the note (AC1 to AC3).
    """
    command = "/uphold" if ruling.status == "upheld" else "/dismiss"
    if not is_approver_comment(comment, approvers):
        return ledger, (
            f"Ignored `{command}` from {comment.author} ({not_approver_reason(comment)}): "
            "only an approver can rule on a disputed finding."
        )
    if not ruling.ids:
        return (
            ledger,
            f"`{command}` changed nothing: name the findings, for example `{command} R3`.",
        )
    known = {finding.id for finding in ledger.findings}
    lines: list[str] = []
    for finding_id in ruling.ids:
        if latest.get(finding_id, comment.id) != comment.id:
            lines.append(
                f"- {finding_id}: changed nothing. A later ruling (comment "
                f"{latest[finding_id]}) replaced this one."
            )
        elif finding_id not in known:
            open_ids = ", ".join(ledger.disputed_ids()) or "none"
            lines.append(
                f"- {finding_id}: changed nothing. This PR has no finding {finding_id}. "
                f"Open disputed ids: {open_ids}"
            )
        else:
            try:
                ledger = ledger.rule(
                    finding_id, ruling.status, by=comment.author, reason=ruling.reason
                )
                lines.append(f"- {finding_id}: disputed, now {ruling.status}.")
            except LedgerError as error:
                lines.append(f"- {finding_id}: changed nothing. {error}")
    return ledger, f"Ruling by {comment.author}:\n" + "\n".join(lines)


def sync_disputed_label(github: GitHub, pr: int, ledger: Ledger) -> None:
    """Make the ai:disputed label match the ledger: on while a finding is disputed, off when none
    is (spec 006 AC12).

    Why best effort: the label only shows the state; the ledger is the record, and the ready check
    and the fix gate read the ledger. A label change GitHub refuses is printed and made again at
    the next run; it never undoes a saved ruling.
    """
    try:
        labels = github.pull_request(pr).labels
        if ledger.disputed_ids() and DISPUTED not in labels:
            github.add_labels(pr, [DISPUTED])
        elif not ledger.disputed_ids() and DISPUTED in labels:
            github.remove_label(pr, DISPUTED)
    except GitHubError as error:
        print(f"The {DISPUTED} label was not updated: {error}", file=sys.stderr)


def mark_ready(github: GitHub, project: Project, *, pr: int, label: bool) -> int:
    """`harness-ledger ready <pr> [--label]`: mark the PR ready, unless a dispute is open (spec
    006 AC12). 0 marked ready, 1 refused or failed.

    Why in code: an open dispute must stop the PR from being marked ready whoever asks, so the
    harness checks the ledger itself instead of trusting an instruction to the team. The guard
    stops every role from marking ready any other way (vidhi.core.guard, best effort).

    How: read the ledger; with a disputed finding, print the ids and what the owner can do, and
    change nothing. Otherwise mark a draft ready for review, add ai:ready-to-merge when label is
    asked for (the owner's /vidhi:run), and bring the ai:disputed label in line.
    """
    try:
        ledger = load_ledger(github, project, pr)
        disputed = ledger.disputed_ids()
        if disputed:
            print(
                f"Not marked ready: disputes still open on PR {pr}: {', '.join(disputed)}. "
                "An approver rules on each with /uphold <id> or /dismiss <id>.",
                file=sys.stderr,
            )
            return 1
        if github.pull_request(pr).draft:
            github.mark_ready(pr)
        if label:
            github.add_labels(pr, [READY_TO_MERGE])
    except (LedgerError, GitHubError) as error:
        print(f"Not marked ready: {error}", file=sys.stderr)
        return 1
    sync_disputed_label(github, pr, ledger)
    return 0


def _require_owner(
    github: GitHub, status: str, *, role: str | None, approvers: frozenset[str]
) -> None:
    """Refuse an owner-only move unless an approver makes it with their own sign-in.

    Why two checks: a team run has a role, so it is refused at once; and since an agent can try to
    drop its role, the move also needs the token to belong to the owner. A team run is not given
    the owner's token and is kept from stored sign-ins (vidhi.adapters.claude_cli.minimal_env,
    guarded best effort by vidhi.core.guard), so the second check stops a run that lost its role,
    unless it also reached the owner's sign-in by a way the guard missed.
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

    How: vidhi.adapters.git resolves base first (an unknown commit or an option-looking value raises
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
            print(error, file=sys.stderr)
            sys.exit(2)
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
        elif args.command == "ready":
            code = mark_ready(github, project, pr=args.pr, label=args.label)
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
