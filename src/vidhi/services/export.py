"""harness-export: writes run records and findings to a file, one JSON line each, so they can be
judged later without GitHub. Only trusted comments count.
"""

import json
import re
from pathlib import Path
from urllib.parse import unquote

from vidhi.core.commands import FINDING_ID, INVALID, VALID
from vidhi.core.github import Comment, GitHubError
from vidhi.core.ledger import BLOCK_COMMAND, Finding, Ledger, LedgerError
from vidhi.core.markers import Marker
from vidhi.core.outcome import Outcome
from vidhi.core.owner import is_approver_comment
from vidhi.core.pr_record import MetricsSource, PrRecord
from vidhi.core.project import Project
from vidhi.core.question_counts import question_counts
from vidhi.core.run_record import WHOLE_RECORD, read_run_records
from vidhi.services.metrics_counts import pr_counts, ticket_verdicts

# Run record fields that harness-step percent-encodes (vidhi.core.run_record.RunDetails); the export
# decodes them, so a reader gets the plain values.
ENCODED = ("models", "model", "command", "prompt", "transcript")
# The owner's word on a finding, as the first words of a comment: "valid R3", "invalid R3", and
# "block R3" (vidhi.core.ledger.BLOCK_COMMAND), which makes a finding blocking.
VERDICT = re.compile(rf"\A\s*({VALID.word}|{INVALID.word})\s+({FINDING_ID})\b")
# Ledger statuses that are the owner's decisions on a disputed finding.
OWNER_STATUSES = ("upheld", "dismissed")


# Exempt from the argument limit: each is one fact about the run, named at every call.
def run_export(  # noqa: PLR0913
    source: MetricsSource,
    *,
    project: Project,
    approvers: frozenset[str],
    trusted: frozenset[str],
    out: Path,
    partial: bool = False,
) -> Outcome:
    """Write the export file and report the counts. The old file is kept if anything fails."""
    try:
        prs = sorted(source.metric_prs(), key=lambda pr: pr.number)
    except GitHubError as error:
        outcome = Outcome(code=1)
        outcome.warn(f"Export file unchanged: {error}")
        return outcome
    outcome = Outcome()
    lines: list[dict[str, object]] = []
    skipped = 0
    for pr in prs:
        pr_lines, pr_skipped = pr_export(
            pr, project=project.id, approvers=approvers, trusted=trusted, outcome=outcome
        )
        lines += pr_lines
        skipped += pr_skipped
    runs = sum(1 for line in lines if line["kind"] == "run")
    findings = len(lines) - runs
    lines += _count_lines(prs, project=project.id, trusted=trusted, partial=partial)
    _write(out, lines)
    outcome.say(f"Wrote {runs} run lines and {findings} finding lines to {out}.")
    outcome.say(f"Skipped {skipped} malformed record{'' if skipped == 1 else 's'}.")
    return outcome


def pr_export(
    pr: PrRecord,
    *,
    project: str,
    approvers: frozenset[str],
    trusted: frozenset[str],
    outcome: Outcome,
) -> tuple[list[dict[str, object]], int]:
    """The lines for one PR, and how many records could not be read."""
    comments = [c for c in pr.comments if c.author in trusted]
    lines: list[dict[str, object]] = []
    for comment in comments:
        for record in read_run_records([comment], project=project, trusted=trusted):
            lines.append(_run_line(record, comment, pr=pr.number, project=project))
    lines += _question_lines(pr, project=project, trusted=trusted)
    skipped = sum(1 for c in comments if _malformed_record(c, project=project))
    try:
        ledger = _ledger(comments, project)
    except LedgerError as error:
        outcome.warn(f"PR {pr.number}: ledger skipped: {error}")
        return lines, skipped + 1
    for finding in ledger.findings:
        lines.append(
            _finding_line(
                finding, pr=pr.number, project=project, approvers=approvers, comments=pr.comments
            )
        )
    return lines, skipped


def _count_lines(
    prs: list[PrRecord], *, project: str, trusted: frozenset[str], partial: bool
) -> list[dict[str, object]]:
    """One line per merged PR: its blocking findings per review and whether its ticket was
    clean."""
    clean = ticket_verdicts(prs, project=project, trusted=trusted, partial=partial)
    lines: list[dict[str, object]] = []
    for pr in prs:
        if pr.state != "merged":
            continue
        counts = pr_counts(pr, project=project, trusted=trusted)
        lines.append(
            {
                "kind": "review_counts",
                "project": project,
                "pr": pr.number,
                "issue": pr.issue_number,
                "blocking": counts.blocking if counts else None,
                "dismissed": counts.dismissed if counts else None,
                "clean": clean[pr.number],
            }
        )
    return lines


def _question_lines(
    pr: PrRecord, *, project: str, trusted: frozenset[str]
) -> list[dict[str, object]]:
    """One line per step that has a question count on the issue the PR closes."""
    counts = question_counts(pr.issue_comments, project=project, trusted=trusted)
    return [
        {
            "kind": "questions",
            "project": project,
            "pr": pr.number,
            "issue": pr.issue_number,
            "step": step,
            "count": count,
        }
        for step, count in counts.items()
    ]


def _run_line(record: Marker, comment: Comment, *, pr: int, project: str) -> dict[str, object]:
    """One run record as a line: where it came from, and all its fields with encoded ones
    decoded."""
    fields = {
        name: unquote(value) if name in ENCODED and isinstance(value, str) else value
        for name, value in record.fields.items()
    }
    return {
        "kind": "run",
        "project": project,
        "pr": pr,
        "author": comment.author,
        "created_at": comment.created_at,
        "fields": fields,
    }


def _finding_line(
    finding: Finding,
    *,
    pr: int,
    project: str,
    approvers: frozenset[str],
    comments: tuple[Comment, ...],
) -> dict[str, object]:
    """One finding as a line: every ledger field, plus the owner's judgements on it."""
    line: dict[str, object] = {"kind": "finding", "project": project, "pr": pr}
    line.update(finding.as_data())
    line["history"] = list(finding.history)
    line["judgements"] = judgements(finding, comments, approvers)
    return line


def judgements(
    finding: Finding, comments: tuple[Comment, ...], approvers: frozenset[str]
) -> list[str]:
    """What the owner said about a finding, such as upheld, dismissed or valid. Only approvers' own
    words count.
    """
    found = [status for status in (*finding.history, finding.status) if status in OWNER_STATUSES]
    if finding.is_accepted_risk:
        found = ["accepted risk" if status == "dismissed" else status for status in found]
    verdict = ""
    blocked = False
    for comment in comments:
        if not is_approver_comment(comment, approvers):
            continue
        match = VERDICT.match(comment.body)
        if match and match.group(2) == finding.id:
            verdict = match.group(1)
        block = BLOCK_COMMAND.match(comment.body)
        blocked = blocked or bool(block and block.group(1) == finding.id)
    # On a resolved or dismissed finding the command changes nothing.
    blocked = blocked and finding.status not in ("resolved", "dismissed")
    return found + ([verdict] if verdict else []) + (["made blocking"] if blocked else [])


def _malformed_record(comment: Comment, *, project: str) -> bool:
    """Whether a comment is one of this project's run records but cannot be read."""
    body = comment.body.strip()
    if not WHOLE_RECORD.fullmatch(body) or f"project={project} " not in body:
        return False
    return not read_run_records([comment], project=project, trusted=frozenset({comment.author}))


def _ledger(comments: list[Comment], project: str) -> Ledger:
    """This project's ledger from the comments, or an empty one; a broken one raises."""
    for comment in comments:
        ledger = Ledger.from_comment(comment.body, project=project)
        if ledger is not None:
            return ledger
    return Ledger()


def _write(out: Path, lines: list[dict[str, object]]) -> None:
    """Write beside the target, then swap it in one step: a crash never leaves half a file."""
    # ASCII escapes keep every line on one line: a raw U+2028 or U+0085 in agent-written text
    # would split it for readers that break lines on them (Python's splitlines does).
    text = "".join(json.dumps(line) + "\n" for line in lines)
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(".jsonl.partial")
    partial.write_text(text, encoding="utf-8", newline="\n")
    partial.replace(out)
