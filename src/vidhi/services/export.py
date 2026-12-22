"""harness-export: run records and findings as JSON Lines, for evals.

    GITHUB_TOKEN=$(gh auth token) HARNESS_OWNER=<login> VIDHI_AGENT_SLUG=<slug> harness-export

Writes `.harness/metrics/export.jsonl`: one line per run record and one per finding, PR by PR,
with the owner's judgements on each finding. Why a file of its own: evals and dashboards can read
it without GitHub, a token or this package. It only reads from GitHub, through the same source as
the metrics (vidhi.adapters.metrics_source). The old file is replaced only when the whole run
succeeds.

What counts is what the metrics trust: this project's records, from the owner, the agent App or
GitHub Actions, run records only as whole comments. A record that looks like this project's but
cannot be read, and a ledger that cannot be read, are skipped and counted, never guessed.
"""

import json
import re
from dataclasses import asdict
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

# Run record fields that harness-step percent-encodes (vidhi.core.run_record.RunDetails); the export
# decodes them, so a reader gets the plain values.
ENCODED = ("models", "model", "command", "prompt", "transcript")
# The owner's word on a finding, as the first words of a comment: "valid R3", "invalid R3", and
# "block R3" (vidhi.core.ledger.BLOCK_COMMAND), which makes a finding blocking.
VERDICT = re.compile(rf"\A\s*({VALID.word}|{INVALID.word})\s+({FINDING_ID})\b")
# Ledger statuses that are the owner's decisions on a disputed finding.
OWNER_STATUSES = ("upheld", "dismissed")


def run_export(
    source: MetricsSource,
    *,
    project: Project,
    approvers: frozenset[str],
    trusted: frozenset[str],
    out: Path,
) -> Outcome:
    """Write the export file and say how many lines and skipped records there were. Code 0 on
    success, 1 when GitHub fails (the old file is then left as it was).

    How: read every PR first, build every line in memory, then write the file beside its place
    and swap it in, so a crash never leaves half a file.
    """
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
    _write(out, lines)
    runs = sum(1 for line in lines if line["kind"] == "run")
    outcome.say(f"Wrote {runs} run lines and {len(lines) - runs} finding lines to {out}.")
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
    """The lines for one PR (its runs, then its findings) and how many records were skipped.

    A PR with no records and no ledger gives no lines. A ledger that cannot be read is skipped
    with a warning added to the run's outcome.
    """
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
    line.update(asdict(finding))
    line["history"] = list(finding.history)
    line["judgements"] = judgements(finding, comments, approvers)
    return line


def judgements(
    finding: Finding, comments: tuple[Comment, ...], approvers: frozenset[str]
) -> list[str]:
    """The owner's judgements on a finding: "upheld" or "dismissed" from the ledger, then the
    owner's latest "valid" or "invalid", then "made blocking" (not for a resolved or dismissed
    finding).

    Why only the owner's: these are the labels an eval learns from, and anyone with access can
    comment on a PR. How: walk the finding's statuses for the owner's dispute decisions; walk the
    comments in order, keeping only those an approver wrote themselves (any approver counts as the
    owner; Claude's footer disqualifies, vidhi.core.owner), so a later verdict replaces an earlier
    one.
    """
    found = [status for status in (*finding.history, finding.status) if status in OWNER_STATUSES]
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
    """Whether a trusted comment is shaped like one of this project's run records but cannot be
    read as one (a missing field, a word where a number belongs).

    Only a comment that is nothing but a record counts, so text that merely quotes a marker (a
    ledger reply, a discussion) is never reported as malformed.
    """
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
