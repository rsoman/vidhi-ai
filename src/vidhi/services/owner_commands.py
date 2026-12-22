"""The finding ledger's commands: what agents and the owner may change, and the checks on each.

`upheld` and `dismissed` are the owner's decisions: refused when the run has a role.

`add` runs every finding through the evidence check and stops the loop (label ai:stuck) when a
finding repeats a resolved one. `move` to resolved on a bug runs the regression check first.
`commands` applies the owner's `block R3`, `/uphold R3` and `/dismiss R3` comments that have no
answer yet; harness-step runs it before every PR step too. `ready` marks the PR ready, and with
--label adds ai:ready-to-merge, only while no dispute is open. The command line is
vidhi.cli.ledger.
"""

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.git import diff_text, hunks
from vidhi.core.constants import DISPUTED_LABEL, READY_TO_MERGE_LABEL, STUCK_LABEL
from vidhi.core.context import PrContext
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
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.project import Project
from vidhi.core.root_steps import BY_REVIEWER, parse_root
from vidhi.core.run_record import read_run_records
from vidhi.services.fix_loop import check_regression, matches_resolved
from vidhi.services.root_commands import latest_roots, root_reply

# Moves only the owner may make: deciding a dispute. Agents run with HARNESS_ROLE.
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
    context: PrContext[GitHub],
    *,
    pr: int,
    findings_json: str,
    changed: dict[str, list[tuple[int, int]]],
) -> Outcome:
    """Add a reviewer's or QA's findings to the ledger: code 0 if saved, 1 if refused or stopped.

    Why one command: agents never edit the ledger comment, so every finding passes the same checks.

    How, for each finding in the JSON list:
    1. validate it (Finding.from_dict);
    2. take its round from the trusted run records, never from the agent's own claim;
    3. if it repeats a resolved finding, label the PR ai:stuck, say so, and stop;
    4. run the evidence check (admit), which may post it as non-blocking with the reason.
    All findings are saved together at the end, so a refusal leaves the ledger unchanged.
    """
    github, project = context.github, context.project
    try:
        items: Any = json.loads(findings_json)
        if not isinstance(items, list):
            raise LedgerError("Findings must be a JSON list")
        ledger = load_ledger(github, project, pr)
        records = read_run_records(github.comments(pr), project=project.id, trusted=context.trusted)
        for item in cast(list[Any], items):
            if not isinstance(item, dict):
                raise LedgerError("Each finding must be a JSON object")
            finding = Finding.from_dict(cast(dict[str, Any], item))
            # The round comes from the run records, not from the agent's own claim.
            round_number = 1 + sum(1 for r in records if r.fields["step"] == finding.step)
            repeat = matches_resolved(ledger, finding)
            if repeat:
                github.add_labels(pr, [STUCK_LABEL])
                github.create_comment(
                    pr, f"Loop stopped: {repeat} Owner: `/fix` for one more round."
                )
                return Outcome(code=1)
            admitted = admit(finding, round_number=round_number, changed=changed)
            ledger = ledger.add(replace(admitted, round=round_number, root_set_by=BY_REVIEWER))
    except (json.JSONDecodeError, LedgerError, TypeError) as error:
        return _refused(f"Ledger unchanged: {error}")
    save_ledger(github, pr=pr, ledger=ledger, project=project.id)
    return Outcome()


@dataclass(frozen=True)
class FindingMove:
    """One requested move of a finding: which one, to what status, and the answer that goes with
    it. A bug moved to resolved also names the fix commit and the test that proves it."""

    finding_id: str
    status: str
    reply: str
    fix_sha: str | None = None
    test_path: str | None = None


def move_finding(
    context: PrContext[GitHub],
    move: FindingMove,
    *,
    pr: int,
    repo: Path | None = None,
    role: str | None = None,
) -> Outcome:
    """Move one finding to a new status; code 0 if saved, 1 if refused.

    How: upheld and dismissed need an approver (only the owner decides disputes, and any of the
    project's approvers counts as the owner; see _require_owner); a bug is resolved only after
    check_regression proves the fix with its test; then Ledger.move applies the allowed status
    moves, the result is saved and the ai:disputed label follows it (sync_disputed_label). role is
    the run's team role, None in the owner's own session.
    """
    github, project = context.github, context.project
    ledger = load_ledger(github, project, pr)
    checked = False
    try:
        if move.status in OWNER_MOVES:
            _require_owner(github, move.status, role=role, approvers=context.approvers)
        finding = ledger.get(move.finding_id)
        if move.status == "resolved" and finding.bug:
            if repo is None or move.fix_sha is None or move.test_path is None:
                raise LedgerError(f"{move.finding_id} is a bug: give --fix SHA and --test PATH")
            result = check_regression(repo, project, fix_sha=move.fix_sha, test_path=move.test_path)
            if not result.passed:
                raise LedgerError(result.message)
            checked = True
        ledger = ledger.move(
            move.finding_id, move.status, reply=move.reply, regression_checked=checked
        )
    except LedgerError as error:
        return _refused(f"Ledger unchanged: {error}")
    save_ledger(github, pr=pr, ledger=ledger, project=project.id)
    # A dispute opened or settled here shows on the PR the same way as by comment.
    outcome = Outcome()
    sync_disputed_label(github, pr, ledger, outcome)
    return outcome


def apply_owner_commands(context: PrContext[GitHub], *, pr: int) -> Outcome:
    """Act on the owner's commands not answered yet: `block R3` and the rulings `/uphold R3`,
    `/dismiss R3`. Code 0 done, 1 when nothing could be applied.

    Why answered once: every harness-step runs this, so a command must not be applied or replied to
    twice. The harness's reply carries a marker naming the command's comment id, and only replies
    from trusted accounts count, so nobody can silence a command by forging an answer. Why all at
    once: the rulings waiting when a step runs are applied together, before its gates, so one fix
    round covers them all.

    How:
    1. read the comments and the ledger; a failure stops here with a message, nothing applied,
       except GitHub refusing the token (401 or 403), which is raised for the caller to name;
    2. collect the ids already answered: harness-command markers in trusted comments;
    3. find, for each finding id, the newest waiting ruling from an approver (_latest_rulings), so
       an older one is replaced instead of applied;
    4. for each unanswered command, oldest first, build its reply and apply it to the ledger in
       memory: `block <id>` through _block_reply, a ruling through _ruling_reply;
    5. save the ledger once, if anything changed; a save GitHub refuses stops here with a message
       and posts nothing, so every command stays unanswered and the next run tries again;
    6. post the replies, then bring the ai:disputed label in line with the ledger
       (sync_disputed_label).
    """
    github, project = context.github, context.project
    approvers, trusted = context.approvers, context.trusted
    try:
        comments = github.comments(pr)
        ledger = load_ledger(github, project, pr)
    except LedgerError as error:
        return _refused(f"Owner commands not applied: {error}")
    except GitHubError as error:
        # A refused token is not a problem with the commands: the caller names it, as it does for
        # every other call that token makes.
        if error.status in (401, 403):
            raise
        return _refused(f"Owner commands not applied: {error}")
    answered = {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="command", project=project.id)
    }
    waiting = [comment for comment in comments if comment.id not in answered]
    latest = _latest_rulings(waiting, approvers)
    latest_root = latest_roots(waiting, approvers)
    before = ledger
    replies: list[str] = []
    for comment in waiting:
        answer = _answer(ledger, comment, approvers, latest, latest_root)
        if answer is None:
            continue
        ledger, text = answer
        marker = f"<!-- harness-command v1 project={project.id} comment={comment.id} -->"
        replies.append(f"{text}\n{marker}")
    if ledger != before:
        try:
            save_ledger(github, pr=pr, ledger=ledger, project=project.id)
        except GitHubError as error:
            return _refused(
                f"Owner commands not applied: could not save the findings record: {error}"
            )
    for reply in replies:
        github.create_comment(pr, reply)
    outcome = Outcome()
    sync_disputed_label(github, pr, ledger, outcome)
    return outcome


def _answer(
    ledger: Ledger,
    comment: Comment,
    approvers: frozenset[str],
    latest: dict[str, int],
    latest_root: dict[str, int],
) -> tuple[Ledger, str] | None:
    """The ledger and the reply for a comment that holds a command, or None for any other."""
    block = BLOCK_COMMAND.match(comment.body)
    if block is not None:
        return _block_reply(ledger, comment, block.group(1), approvers)
    ruling = parse_ruling(comment.body)
    if ruling is not None:
        return _ruling_reply(ledger, comment, ruling, approvers, latest)
    root = parse_root(comment.body)
    if root is not None:
        return root_reply(ledger, comment, root, approvers, latest_root)
    return None


def _latest_rulings(comments: list[Comment], approvers: frozenset[str]) -> dict[str, int]:
    """For each finding id, the comment id of the newest waiting ruling an approver wrote.

    Why: when the owner changes their mind before the next step runs, the latest ruling wins and the
    older ones are only answered. Rulings from anyone else never win, so they cannot replace an
    approver's.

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
    """The ledger after one `block <id>` comment, and the reply to it.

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
    """The ledger after one `/uphold` or `/dismiss` comment, and the reply to it.

    How:
    1. from anyone but an approver writing themselves: nothing changes, and the reply says why and
       that only an approver can rule;
    2. no id named: the reply shows how to write one;
    3. otherwise one line per id, each on its own:
       - a newer waiting ruling names the same id: "replaced", naming that comment;
       - an id the PR does not have: the open disputed ids;
       - Ledger.rule refuses a finding that is not disputed with its status and the pointer to a new
         issue;
       - otherwise the change, old status and new, and the reason goes in the note.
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


def sync_disputed_label(github: GitHub, pr: int, ledger: Ledger, outcome: Outcome) -> None:
    """Make the ai:disputed label match the ledger: on while a finding is disputed, off when none
    is.

    Why best effort: the label only shows the state; the ledger is the record, and the ready check
    and the fix gate read the ledger. A label change GitHub refuses is added to the outcome as a
    warning, without changing its code, and made again at the next run; it never undoes a saved
    ruling.
    """
    try:
        labels = github.pull_request(pr).labels
        if ledger.disputed_ids() and DISPUTED_LABEL not in labels:
            github.add_labels(pr, [DISPUTED_LABEL])
        elif not ledger.disputed_ids() and DISPUTED_LABEL in labels:
            github.remove_label(pr, DISPUTED_LABEL)
    except GitHubError as error:
        outcome.warn(f"The {DISPUTED_LABEL} label was not updated: {error}")


def mark_ready(github: GitHub, project: Project, *, pr: int, label: bool) -> Outcome:
    """`harness-ledger ready <pr> [--label]`: mark the PR ready, unless a dispute is open. Code 0
    marked ready, 1 refused or failed.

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
            return _refused(
                f"Not marked ready: disputes still open on PR {pr}: {', '.join(disputed)}. "
                "An approver rules on each with /uphold <id> or /dismiss <id>."
            )
        if github.pull_request(pr).draft:
            github.mark_ready(pr)
        if label:
            github.add_labels(pr, [READY_TO_MERGE_LABEL])
    except (LedgerError, GitHubError) as error:
        return _refused(f"Not marked ready: {error}")
    outcome = Outcome()
    sync_disputed_label(github, pr, ledger, outcome)
    return outcome


def _refused(message: str) -> Outcome:
    """A refusal: the message as an error line and code 1."""
    outcome = Outcome(code=1)
    outcome.warn(message)
    return outcome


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
    """Line ranges changed in each file since base (the head of the previous review), as the round 2
    "untouched code" rule needs them.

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
