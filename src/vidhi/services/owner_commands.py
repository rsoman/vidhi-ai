"""The commands that change the findings list, with the checks on each. Only an approver may uphold
or dismiss.
"""

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.git import diff_text, hunks
from vidhi.core.commands import APPROVE_PLAN, DEFER, DISMISS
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
    check_letter,
    parse_defer,
    parse_ruling,
    save_ledger,
)
from vidhi.core.markers import read_markers
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment, not_approver_reason
from vidhi.core.part_findings import held
from vidhi.core.project import Project
from vidhi.core.risks import only_approver, propose
from vidhi.core.root_line import with_root_line
from vidhi.core.root_steps import BY_REVIEWER, parse_root
from vidhi.core.run_record import read_run_records
from vidhi.core.spec_pr import given_up
from vidhi.core.steps import PLAN_CHALLENGE
from vidhi.core.team_message import working, your_turn
from vidhi.services.defer_finding import defer_reply
from vidhi.services.fix_loop import check_regression, matches_resolved
from vidhi.services.ledger_load import load_ledger as load_ledger
from vidhi.services.parts import apply_answers, show_answers, withdraw_closed
from vidhi.services.root_commands import latest_roots, root_reply
from vidhi.services.team_post import post_team

# Moves only the owner may make: deciding a dispute. Agents run with HARNESS_ROLE.
OWNER_MOVES = frozenset({"upheld", "dismissed"})


def add_findings(
    context: PrContext[GitHub],
    *,
    pr: int,
    findings_json: str,
    changed: dict[str, list[tuple[int, int]]],
) -> Outcome:
    """Add a reviewer's or QA's findings. All are saved together, so a refusal changes nothing."""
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
            finding = with_root_line(Finding.from_dict(cast(dict[str, Any], item)))
            if finding.part_call and finding.part_call.chosen:
                raise LedgerError(f"{finding.id}: only the owner's answer sets what was chosen")
            if finding.harm or finding.status == "proposed":
                raise LedgerError(f"{finding.id}: a finding becomes a risk only with `move`")
            check_letter(finding)
            # The round comes from the run records, not from the agent's own claim.
            round_number = 1 + sum(1 for r in records if r.fields["step"] == finding.step)
            # Two problems with one promise look alike; the plan has its own limit on rounds.
            planned = finding.step == PLAN_CHALLENGE
            repeat = None if planned else matches_resolved(ledger, finding)
            if repeat:
                github.add_labels(pr, [STUCK_LABEL])
                post_team(context.github, pr, your_turn(f"Loop stopped: {repeat}"))
                return Outcome(code=1)
            admitted = admit(finding, round_number=round_number, changed=changed)
            ledger = ledger.add(replace(admitted, round=round_number, root_set_by=BY_REVIEWER))
    except (json.JSONDecodeError, LedgerError, TypeError) as error:
        return refused(f"Ledger unchanged: {error}")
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
    harm: str = ""


def move_finding(
    context: PrContext[GitHub],
    move: FindingMove,
    *,
    pr: int,
    repo: Path | None = None,
    role: str | None = None,
) -> Outcome:
    """Move one finding to a new status, with the checks that status needs."""
    github, project = context.github, context.project
    ledger = load_ledger(github, project, pr)
    checked = False
    try:
        finding = ledger.get(move.finding_id)
        _not_held(ledger, finding, move.status, role)
        if move.status == "proposed":
            _may_propose(context, role)
            save_ledger(
                github,
                pr=pr,
                ledger=propose(ledger, move.finding_id, move.harm),
                project=project.id,
            )
            return Outcome()
        closes = move.status == "dismissed" or (
            move.status == "resolved" and role != "lead-engineer"
        )
        if finding.status == "proposed" and role and closes:
            raise LedgerError(only_approver(move.finding_id))
        if move.status in OWNER_MOVES:
            require_owner(github, move.status, role=role, approvers=context.approvers)
        if role == "engineer" and move.status == "resolved" and finding.step == PLAN_CHALLENGE:
            raise LedgerError(f"The lead engineer closes {move.finding_id} in the next challenge")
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
        return refused(f"Ledger unchanged: {error}")
    save_ledger(github, pr=pr, ledger=ledger, project=project.id)
    # A dispute opened or settled here shows on the PR the same way as by comment.
    outcome = Outcome()
    sync_disputed_label(github, pr, ledger, outcome)
    withdraw_closed(context, pr, ledger)
    return outcome


def _not_held(ledger: Ledger, finding: Finding, status: str, role: str | None) -> None:
    """Refuse to answer a finding while the owner has the question on its part."""
    if finding.id not in held(ledger.findings) or status in OWNER_MOVES:
        return
    if role == "lead-engineer" and status == "resolved":
        return
    raise LedgerError(f"{finding.id} waits for the owner's answer about its part; leave it")


def _may_propose(context: PrContext[GitHub], role: str | None) -> None:
    """Refuse a proposal from anyone but the engineer or an approver."""
    if role is None:
        require_owner(context.github, "proposed", role=role, approvers=context.approvers)
    elif role != "engineer":
        raise LedgerError(f"Only the engineer proposes a risk, not {role}")


def apply_owner_commands(context: PrContext[GitHub], *, pr: int, defer: bool = True) -> Outcome:
    """Act on the owner's commands that have no answer yet, so that none is applied twice. defer
    is False where the token may not open issues; a /defer then waits for a run that may."""
    github, project = context.github, context.project
    approvers, trusted = context.approvers, context.trusted
    try:
        comments = github.comments(pr)
        ledger = load_ledger(github, project, pr)
    except LedgerError as error:
        return refused(f"Owner commands not applied: {error}")
    except GitHubError as error:
        # A refused token is not a problem with the commands: the caller names it, as it does for
        # every other call that token makes.
        if error.status in (401, 403):
            raise
        return refused(f"Owner commands not applied: {error}")
    answered = {
        int(marker.fields["comment"])
        for comment in comments
        if comment.author in trusted
        for marker in read_markers(comment.body, kind="command", project=project.id)
    }
    waiting = [comment for comment in comments if comment.id not in answered]
    records = read_run_records(comments, project=project.id, trusted=trusted)
    known = Known(
        approvers,
        _latest_rulings(waiting, approvers),
        latest_roots(waiting, approvers),
        given_up(ledger.findings, records),
    )
    before = ledger
    try:
        ledger, replies = _apply(context, pr, ledger, waiting, known, defer=defer)
    except GitHubError as error:
        return refused(f"Owner commands not applied: could not open the issue: {error}")
    answers = apply_answers(context, pr, ledger)
    ledger, replies = answers.ledger, replies + answers.replies
    if ledger != before:
        try:
            save_ledger(github, pr=pr, ledger=ledger, project=project.id)
        except GitHubError as error:
            return refused(
                f"Owner commands not applied: could not save the findings record: {error}"
            )
    for reply in replies:
        post_team(context.github, pr, working(reply))
    show_answers(context, pr, answers)
    withdraw_closed(context, pr, ledger)
    outcome = Outcome()
    sync_disputed_label(github, pr, ledger, outcome)
    return outcome


def _apply(  # noqa: PLR0913 (what one pass over the comments needs, named at its one call)
    context: PrContext[GitHub],
    pr: int,
    ledger: Ledger,
    waiting: list[Comment],
    known: "Known",
    *,
    defer: bool,
) -> tuple[Ledger, list[str]]:
    """The list with each waiting command applied, and the replies to post once it is saved."""
    replies: list[str] = []
    for comment in waiting:
        deferrals = parse_defer(comment.body)
        if deferrals and not defer:
            continue
        answer = (
            defer_reply(context, pr, ledger, comment, deferrals)
            if deferrals
            else _answer(ledger, comment, known)
        )
        if answer is None:
            continue
        ledger, text = answer
        project = context.project.id
        marker = f"<!-- harness-command v1 project={project} comment={comment.id} -->"
        replies.append(f"{text}\n{marker}")
    return ledger, replies


@dataclass(frozen=True)
class Known:
    """What answering a command needs: the approvers, the newest ruling and root comment for each
    finding, and the findings the team could not close."""

    approvers: frozenset[str]
    latest: dict[str, int]
    latest_root: dict[str, int]
    given_up: frozenset[str]


def _answer(ledger: Ledger, comment: Comment, known: Known) -> tuple[Ledger, str] | None:
    """The ledger and the reply for a comment that holds a command, or None for any other."""
    block = BLOCK_COMMAND.match(comment.body)
    if block is not None:
        return _block_reply(ledger, comment, block.group(1), known.approvers)
    ruling = parse_ruling(comment.body)
    if ruling is not None:
        return _ruling_reply(ledger, comment, ruling, known)
    root = parse_root(comment.body)
    if root is not None:
        return root_reply(ledger, comment, root, known.approvers, known.latest_root)
    return None


def _latest_rulings(comments: list[Comment], approvers: frozenset[str]) -> dict[str, int]:
    """For each finding, the newest ruling an approver wrote, so a changed mind wins."""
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
    """Apply one block command and write the reply. Only an approver's own comment
    changes anything.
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
    known: Known,
) -> tuple[Ledger, str]:
    """Apply one /uphold or /dismiss comment and write the reply, one line per finding."""
    command = "/uphold" if ruling.status == "upheld" else "/dismiss"
    if not is_approver_comment(comment, known.approvers):
        return ledger, (
            f"Ignored `{command}` from {comment.author} ({not_approver_reason(comment)}): "
            "only an approver can rule on a disputed finding or a risk."
        )
    if not ruling.ids:
        return (
            ledger,
            f"`{command}` changed nothing: name the findings, for example `{command} R3`.",
        )
    before = {finding.id: finding.status for finding in ledger.findings}
    lines: list[str] = []
    for finding_id in ruling.ids:
        if known.latest.get(finding_id, comment.id) != comment.id:
            lines.append(
                f"- {finding_id}: changed nothing. A later ruling (comment "
                f"{known.latest[finding_id]}) replaced this one."
            )
        elif finding_id not in before:
            open_ids = ", ".join(ledger.disputed_ids()) or "none"
            lines.append(
                f"- {finding_id}: changed nothing. This PR has no finding {finding_id}. "
                f"Open disputed ids: {open_ids}"
            )
        else:
            try:
                ledger = ledger.rule(
                    finding_id,
                    ruling.status,
                    by=comment.author,
                    reason=ruling.reason,
                    given_up=finding_id in known.given_up,
                )
                was = "proposed risk" if before[finding_id] == "proposed" else before[finding_id]
                lines.append(f"- {finding_id}: {was}, now {ruling.status}.")
            except LedgerError as error:
                lines.append(f"- {finding_id}: changed nothing. {error}")
    return ledger, f"Ruling by {comment.author}:\n" + "\n".join(lines)


def sync_disputed_label(github: GitHub, pr: int, ledger: Ledger, outcome: Outcome) -> None:
    """Keep the disputed label matching the list. A refused label change is only a warning."""
    try:
        labels = github.pull_request(pr).labels
        if ledger.disputed_ids() and DISPUTED_LABEL not in labels:
            github.add_labels(pr, [DISPUTED_LABEL])
        elif not ledger.disputed_ids() and DISPUTED_LABEL in labels:
            github.remove_label(pr, DISPUTED_LABEL)
    except GitHubError as error:
        outcome.warn(f"The {DISPUTED_LABEL} label was not updated: {error}")


def mark_ready(github: GitHub, project: Project, *, pr: int, label: bool) -> Outcome:
    """Mark the PR ready, unless a finding still waits for the owner."""
    try:
        ledger = load_ledger(github, project, pr)
        waiting = [finding.id for finding in ledger.undecided()]
        if waiting:
            return refused(
                f"Not marked ready: disputes still open on PR {pr}: {', '.join(waiting)}. "
                "An approver rules on each with /uphold <id> or /dismiss <id>."
            )
        left = [finding.id for finding in ledger.unclosed()]
        if left:
            return refused(
                f"Not marked ready: findings still open on PR {pr}: {', '.join(left)}. "
                f"{_how_to_close(ledger, left)}"
            )
        if github.pull_request(pr).draft:
            github.mark_ready(pr)
        if label:
            github.add_labels(pr, [READY_TO_MERGE_LABEL])
    except (LedgerError, GitHubError) as error:
        return refused(f"Not marked ready: {error}")
    outcome = Outcome()
    sync_disputed_label(github, pr, ledger, outcome)
    return outcome


def _how_to_close(ledger: Ledger, left: list[str]) -> str:
    """What closes these findings. A proposed risk cannot be put off."""
    offered = [i for i in left if ledger.get(i).status == "proposed"]
    ways: list[str] = []
    if offered:
        ways.append(
            f"An approver accepts {', '.join(offered)} with {APPROVE_PLAN.word} or "
            f"{DISMISS.word} <id>."
        )
    if len(offered) < len(left):
        ways.append(f"Fix each other one, or an approver puts it off with {DEFER.word} <id>.")
    return " ".join(ways)


def refused(message: str) -> Outcome:
    """A refusal: the message as an error line and code 1."""
    outcome = Outcome(code=1)
    outcome.warn(message)
    return outcome


def require_owner(
    github: GitHub, status: str, *, role: str | None, approvers: frozenset[str]
) -> None:
    """Refuse an owner-only move from a team run or a token that is not an approver's."""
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
    """The lines changed in each file since the previous review."""
    if not base:
        return {}
    changed: dict[str, list[tuple[int, int]]] = {}
    for hunk in hunks(diff_text(repo, base, "HEAD")):
        if hunk.count:
            changed.setdefault(hunk.file, []).append((hunk.start, hunk.start + hunk.count - 1))
    return changed
