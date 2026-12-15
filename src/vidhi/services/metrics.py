"""harness-metrics: the weekly metrics file (spec 002 AC32 to AC35, plan "Metrics script").

    GITHUB_TOKEN=$(gh auth token) HARNESS_OWNER=<login> VIDHI_AGENT_SLUG=<slug> harness-metrics

Reads every PR of the project's repository and writes `.harness/metrics/prs.csv`, one row per PR,
sorted by number. The old file is replaced only when the whole run succeeds (AC33). Afterwards it
lists finding kinds (the rule cited) seen on 3 or more PRs, for the monthly ratchet (AC34).

Only markers of this project count (AC35), and only from the trusted accounts: the owner, the
project's agent App ("<VIDHI_AGENT_SLUG>[bot]") and GitHub Actions (vidhi.services.run_step.trusted_accounts).
Findings are judged from the ledger: valid if the engineer accepted or the owner upheld them,
invalid if the owner dismissed them, otherwise by an owner comment starting `valid R3` or
`invalid R3`.
"""

import csv
import io
import os
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from vidhi.adapters.github_rest import Comment, GitHubError
from vidhi.core.ledger import Finding, Ledger, LedgerError
from vidhi.core.markers import Marker, read_markers
from vidhi.core.owner import is_approver_comment
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.core.run_record import read_run_records

if TYPE_CHECKING:
    # Only for the type of command_setup's answer; importing it for real here would be circular.
    from vidhi.adapters.metrics_source import GitHubMetricsSource

COLUMNS: tuple[str, ...] = (
    "number", "title", "state", "owner", "created_at", "merged_at", "lead_time_hours",
    "changed_lines", "review_runs", "blocking_first", "nonblocking_first",
    "test_review_blocking_first", "qa_runs", "qa_blocking_first",
    "findings_valid", "findings_invalid", "findings_unjudged",
    "findings_accepted", "findings_rejected", "disputes_upheld", "disputes_dismissed",
    "fix_rounds", "human_catch", "escaped_defects", "ci_first_pass", "rework_commits",
    "ai_runs", "turns_po", "turns_design", "turns_eng", "turns_lead", "turns_qa",
    "ai_duration_min",
    "tokens_po", "tokens_design", "tokens_eng", "tokens_lead", "tokens_qa",
    "tokens_spec", "tokens_tests", "tokens_review_tests", "tokens_implement", "tokens_review",
    "tokens_qa_step", "tokens_triage", "tokens_fix", "tokens_bug",
    "ac_count", "harness_versions", "cache_read_share", "est_usd_total", "est_usd_rework",
    "tokens_rework",
)  # fmt: skip
ROLE_COLUMNS = {
    "product-owner": "po",
    "designer": "design",
    "engineer": "eng",
    "lead-engineer": "lead",
    "qa": "qa",
}
STEP_COLUMNS = {
    "spec": "tokens_spec",
    "tests": "tokens_tests",
    "review-tests": "tokens_review_tests",
    "implement": "tokens_implement",
    "review": "tokens_review",
    "qa": "tokens_qa_step",
    "triage": "tokens_triage",
    "fix": "tokens_fix",
    "bug": "tokens_bug",
    "bug-check": "tokens_bug",
}
# Steps whose second and later rounds are rework (plan "Run records and token usage").
CHECK_STEPS = frozenset({"triage", "review-tests", "review", "qa"})
TOKEN_FIELDS = ("in", "out", "cache_read", "cache_write")
PASSING_CHECKS = frozenset({"success", "skipped", "neutral"})
AC_ITEM = re.compile(r"^\s*-\s+\*\*AC(\d+)\*\*", re.MULTILINE)
JUDGEMENT = re.compile(r"\A\s*(valid|invalid)\s+([RQ]\d+)\b")
ESCAPED = re.compile(r"Defect from #(\d+)")
RECURRING_PRS = 3
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


class MetricsError(Exception):
    """Data the metrics refuse to guess about (for example a PR with both owner labels)."""


@dataclass(frozen=True)
class PrRecord:
    """Everything the metrics need about one PR, read once from GitHub."""

    number: int
    title: str
    state: str  # open, merged or closed
    labels: tuple[str, ...]
    created_at: str
    merged_at: str | None
    additions: int
    deletions: int
    comments: tuple[Comment, ...]
    commit_dates: tuple[str, ...]  # oldest first
    first_commit_checks: tuple[str | None, ...]  # conclusions; None while a check still runs
    spec_text: str | None


class MetricsSource(Protocol):
    """Where the PRs come from: GitHubMetricsSource in real use, a fake in tests."""

    def metric_prs(self) -> list[PrRecord]:
        """Every PR of the repository, open, closed and merged, with what the metrics need."""
        ...

    def escaped_defect_bodies(self) -> list[str]:
        """The bodies of issues labelled escaped-defect ("Defect from #<n>")."""
        ...


def run_metrics(
    source: MetricsSource,
    *,
    project: Project,
    approvers: frozenset[str],
    trusted: frozenset[str],
    out: Path,
) -> int:
    """Write the metrics file and list recurring finding kinds. 0 on success, 1 on failure.

    Why all or nothing: a half-written file would look like real numbers (AC33). How: read every
    PR and escaped defect, build all rows in memory, and only then replace the file; any GitHub,
    data or ledger error on the way leaves the old file and says why. trusted is the set of
    logins whose markers count (the owner, the project's agent App, GitHub Actions).
    """
    try:
        prs = sorted(source.metric_prs(), key=lambda pr: pr.number)
        escaped = escaped_counts(source.escaped_defect_bodies())
        rows = [
            build_row(pr, project=project.id, approvers=approvers, trusted=trusted, escaped=escaped)
            for pr in prs
        ]
        kinds = recurring_kinds(prs, project=project.id, trusted=trusted)
    except (GitHubError, MetricsError, LedgerError) as error:
        print(f"Metrics file unchanged: {error}", file=sys.stderr)
        return 1
    write_csv(out, rows)
    print(f"Wrote {len(rows)} rows to {out}")
    if kinds:
        print(f"Finding kinds on {RECURRING_PRS} or more PRs (monthly ratchet):")
        for rule, numbers in kinds:
            print(f"  {rule}: {len(numbers)} PRs ({', '.join(f'#{n}' for n in numbers)})")
    else:
        print(f"No finding kind on {RECURRING_PRS} or more PRs.")
    return 0


def build_row(
    pr: PrRecord,
    *,
    project: str,
    approvers: frozenset[str],
    trusted: frozenset[str],
    escaped: dict[int, int],
) -> dict[str, str]:
    """One CSV row for one PR, every column of COLUMNS present (empty when unknown).

    How: keep only comments from trusted accounts, read this project's review, QA, test review and
    run markers from them, then fill the PR facts, the finding counts from the ledger and the
    owner's judgements, and the per-role and per-step run columns.
    """
    trusted_comments = [c for c in pr.comments if c.author in trusted]
    reviews = _markers(trusted_comments, "review", project)
    qa = _markers(trusted_comments, "qa", project)
    test_reviews = _markers(trusted_comments, "test-review", project)
    # Run records count only as whole comments, as everywhere else (vidhi.core.run_record): a marker
    # quoted inside a ledger reply or other text could be one an agent planted.
    records = read_run_records(trusted_comments, project=project, trusted=trusted)
    row: dict[str, str] = {
        "number": str(pr.number),
        "title": _plain_text(pr.title),
        "state": pr.state,
        "owner": _owner(pr),
        "created_at": pr.created_at,
        "merged_at": pr.merged_at or "",
        "lead_time_hours": _lead_time(pr),
        "changed_lines": str(pr.additions + pr.deletions),
        "review_runs": str(len(reviews)),
        "blocking_first": _first(reviews, "blocking"),
        "nonblocking_first": _first(reviews, "nonblocking"),
        "test_review_blocking_first": _first(test_reviews, "blocking"),
        "qa_runs": str(len(qa)),
        "qa_blocking_first": _first(qa, "blocking"),
        "human_catch": "true" if "human-catch" in pr.labels else "false",
        "escaped_defects": str(escaped.get(pr.number, 0)),
        "ci_first_pass": _ci_first_pass(pr.first_commit_checks),
        "rework_commits": _rework_commits(pr, trusted_comments, project),
        "ac_count": _ac_count(pr.spec_text),
    }
    row.update(_finding_counts(pr, trusted_comments, project=project, approvers=approvers))
    row.update(_run_columns(records))
    return {column: row.get(column, "") for column in COLUMNS}


def recurring_kinds(
    prs: Iterable[PrRecord], *, project: str, trusted: frozenset[str]
) -> list[tuple[str, list[int]]]:
    """Rules cited by findings on 3 or more PRs (dismissed findings left out), most PRs first."""
    seen: dict[str, list[int]] = {}
    for pr in prs:
        comments = [c for c in pr.comments if c.author in trusted]
        rules = {
            f.rule
            for f in _ledger(comments, project).findings
            if f.rule and _path(f)[-1] != "dismissed"
        }
        for rule in rules:
            seen.setdefault(rule, []).append(pr.number)
    kinds = [(rule, numbers) for rule, numbers in seen.items() if len(numbers) >= RECURRING_PRS]
    return sorted(kinds, key=lambda kind: (-len(kind[1]), kind[0]))


def escaped_counts(bodies: Iterable[str]) -> dict[int, int]:
    """How many escaped-defect issues name each PR, read from "Defect from #<n>"."""
    counts: dict[int, int] = {}
    for body in bodies:
        match = ESCAPED.search(body)
        if match:
            number = int(match.group(1))
            counts[number] = counts.get(number, 0) + 1
    return counts


def write_csv(out: Path, rows: list[dict[str, str]]) -> None:
    """Write beside the target, then swap it in one step: a crash never leaves half a file."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_suffix(".csv.partial")
    partial.write_text(buffer.getvalue(), encoding="utf-8")
    partial.replace(out)


# Row parts


def _owner(pr: PrRecord) -> str:
    """Who built the PR, from its owner label: "ai", "human" or "". Both labels raise
    MetricsError, because the row would otherwise have to guess (AC33)."""
    ai, human = "owner:ai" in pr.labels, "owner:human" in pr.labels
    if ai and human:
        raise MetricsError(f"PR {pr.number} has both owner:ai and owner:human; remove one")
    return "ai" if ai else "human" if human else ""


def _lead_time(pr: PrRecord) -> str:
    """Hours from opening to merge, one decimal; empty for a PR that is not merged."""
    if pr.state != "merged" or not pr.merged_at:
        return ""
    hours = (_time(pr.merged_at) - _time(pr.created_at)).total_seconds() / 3600
    return f"{hours:.1f}"


def _plain_text(text: str) -> str:
    """Text others control (a PR's title, the harness versions in run records) with a leading
    quote when it starts like a formula, so a spreadsheet shows it instead of running it."""
    return f"'{text}" if text.startswith(FORMULA_STARTS) else text


def _first(markers: list[Marker], name: str) -> str:
    """The named field of the first marker (the first round), or empty when there is none."""
    return str(markers[0].fields[name]) if markers else ""


def _ci_first_pass(conclusions: tuple[str | None, ...]) -> str:
    """true if all passed, false if any finished otherwise, empty if none ran or some still run."""
    if not conclusions:
        return ""
    if any(c is not None and c not in PASSING_CHECKS for c in conclusions):
        return "false"
    return "true" if all(c in PASSING_CHECKS for c in conclusions) else ""


def _rework_commits(pr: PrRecord, comments: list[Comment], project: str) -> str:
    """How many commits came after the first review summary: the fixes it caused."""
    reviews = [c for c, _ in _markers_with_comment(comments, "review", project)]
    if not reviews:
        return "0"
    first = _time(reviews[0].created_at)
    return str(sum(1 for date in pr.commit_dates if _time(date) > first))


def _ac_count(spec: str | None) -> str:
    """How many different "- **ACn**" items the PR's spec lists, or empty without one."""
    count = len(set(AC_ITEM.findall(spec))) if spec else 0
    return str(count) if count else ""


def _finding_counts(
    pr: PrRecord, comments: list[Comment], *, project: str, approvers: frozenset[str]
) -> dict[str, str]:
    """Review and QA findings counted by how they were judged and answered.

    How: a finding the engineer accepted or deferred, or the owner upheld, is valid; one the owner
    dismissed is invalid; any other is judged by the owner's latest "valid R3"/"invalid R3"
    comment, or stays unjudged. Disputes and the owner's decisions on them are counted too.
    """
    findings = [f for f in _ledger(comments, project).findings if f.id[0] in "RQ"]
    judged = _owner_judgements(pr.comments, approvers)
    names = ("valid", "invalid", "unjudged", "accepted", "rejected", "upheld", "dismissed")
    counts: dict[str, int] = dict.fromkeys(names, 0)
    for finding in findings:
        path = _path(finding)
        if "upheld" in path or "accepted" in path or "deferred" in path:
            counts["valid"] += 1
        elif "dismissed" in path:
            counts["invalid"] += 1
        elif finding.id in judged:
            counts[judged[finding.id]] += 1
        else:
            counts["unjudged"] += 1
        if "disputed" in path:
            counts["rejected"] += 1
        elif "accepted" in path or "deferred" in path:
            counts["accepted"] += 1
        counts["upheld"] += "upheld" in path
        counts["dismissed"] += "dismissed" in path
    return {
        "findings_valid": str(counts["valid"]),
        "findings_invalid": str(counts["invalid"]),
        "findings_unjudged": str(counts["unjudged"]),
        "findings_accepted": str(counts["accepted"]),
        "findings_rejected": str(counts["rejected"]),
        "disputes_upheld": str(counts["upheld"]),
        "disputes_dismissed": str(counts["dismissed"]),
    }


def _owner_judgements(comments: tuple[Comment, ...], approvers: frozenset[str]) -> dict[str, str]:
    """The approvers' latest `valid R3` or `invalid R3` per finding; nobody else's counts. With
    several approvers the latest verdict of any of them wins (spec 001 AC15). A verdict Claude
    posted under an approver's login (its footer) does not count (vidhi.core.owner)."""
    judged: dict[str, str] = {}
    for comment in comments:
        match = JUDGEMENT.match(comment.body)
        if match and is_approver_comment(comment, approvers):
            judged[match.group(2)] = match.group(1)
    return judged


def _run_columns(records: list[Marker]) -> dict[str, str]:
    """The columns built from run records: runs, turns per role, time, tokens per role and per
    step, rework, cache share, cost and the harness versions seen.

    How: one pass over the records. Token sums stay None (an empty column) until a record that
    has token fields is seen, so older records without them do not read as zero.
    """
    turns = dict.fromkeys(ROLE_COLUMNS.values(), 0)
    tokens: dict[str, int] = {}
    rework_tokens: int | None = None
    usd_total: float | None = None
    usd_rework: float | None = None
    cache_read = all_input = 0
    duration_s = 0
    versions: list[str] = []
    for record in records:
        fields = record.fields
        role = ROLE_COLUMNS.get(str(fields["role"]))
        step = str(fields["step"])
        rework = _is_rework(record)
        if role:
            turns[role] += int(fields.get("turns", 0))
        duration_s += int(fields.get("duration_s", 0))
        version = str(fields.get("harness", ""))
        if version and version not in versions:
            versions.append(version)
        total = _tokens(record)
        if total is not None:
            if role:
                tokens[f"tokens_{role}"] = tokens.get(f"tokens_{role}", 0) + total
            if step in STEP_COLUMNS:
                tokens[STEP_COLUMNS[step]] = tokens.get(STEP_COLUMNS[step], 0) + total
            if rework:
                rework_tokens = (rework_tokens or 0) + total
            cache_read += int(fields["cache_read"])
            all_input += int(fields["in"]) + int(fields["cache_read"]) + int(fields["cache_write"])
        usd = _usd(record)
        if usd is not None:
            usd_total = (usd_total or 0.0) + usd
            if rework:
                usd_rework = (usd_rework or 0.0) + usd
    columns = {f"turns_{role}": str(count) for role, count in turns.items()}
    columns.update({name: str(value) for name, value in tokens.items()})
    columns.update(
        {
            "ai_runs": str(len(records)),
            "ai_duration_min": f"{duration_s / 60:.1f}",
            "fix_rounds": str(sum(1 for r in records if r.fields["step"] == "fix")),
            # Run records come from the agent App too: keep a spreadsheet from running it.
            "harness_versions": _plain_text(" ".join(versions)),
            "cache_read_share": f"{cache_read / all_input:.2f}" if all_input else "",
            "est_usd_total": f"{usd_total:.4f}" if usd_total is not None else "",
            "est_usd_rework": f"{usd_rework:.4f}" if usd_rework is not None else "",
            "tokens_rework": str(rework_tokens) if rework_tokens is not None else "",
        }
    )
    return columns


def _is_rework(record: Marker) -> bool:
    """Whether a run is rework: a fix, a second or later round of a check, or a stuck run."""
    step, fields = str(record.fields["step"]), record.fields
    return (
        step == "fix"
        or (step in CHECK_STEPS and int(fields["round"]) >= 2)
        or fields["outcome"] == "stuck"
    )


def _tokens(record: Marker) -> int | None:
    """Input plus output plus cache tokens, or None for an older record without them."""
    if not all(name in record.fields for name in TOKEN_FIELDS):
        return None
    return sum(int(record.fields[name]) for name in TOKEN_FIELDS)


def _usd(record: Marker) -> float | None:
    """The run's estimated cost, or None when the record has none or it is not a number."""
    try:
        return float(record.fields["est_usd"])
    except (KeyError, ValueError):
        return None


# Helpers


def _markers(comments: list[Comment], kind: str, project: str) -> list[Marker]:
    """This project's markers of one kind in the comments, in order."""
    return [marker for _, marker in _markers_with_comment(comments, kind, project)]


def _markers_with_comment(
    comments: list[Comment], kind: str, project: str
) -> list[tuple[Comment, Marker]]:
    """Each of this project's markers of one kind, with the comment it came
    from (the comment's time is needed for rework commits)."""
    return [
        (comment, marker)
        for comment in comments
        for marker in read_markers(comment.body, kind=kind, project=project)
    ]


def _ledger(comments: list[Comment], project: str) -> Ledger:
    """This project's finding ledger from the comments, or an empty one when there is none."""
    for comment in comments:
        ledger = Ledger.from_comment(comment.body, project=project)
        if ledger is not None:
            return ledger
    return Ledger()


def _path(finding: Finding) -> tuple[str, ...]:
    """Every status a finding has had, ending with the current one."""
    return (*finding.history, finding.status)


def _time(text: str) -> datetime:
    """An ISO 8601 time from GitHub as a datetime (Python 3.11+ reads the trailing Z)."""
    return datetime.fromisoformat(text)


def command_setup(
    command: str,
) -> tuple[Project, frozenset[str], frozenset[str], "GitHubMetricsSource"]:
    """What harness-metrics and harness-export both need before they read anything: the project,
    the approvers' logins (vidhi.services.run_step.approvers), the trusted accounts and a GitHub source. Exits
    with a clear message when any of them is missing or unusable (1 for broken settings; 2 for a
    missing variable, no approver, an approver login that is a bot, or a slug GitHub could not
    have issued).

    Why: both commands judge findings by the owner's word (any approver's, spec 001 AC15) and
    trust only the approvers, the agent App and GitHub Actions, so both refuse to run without an
    approver or the App's slug.
    """
    from vidhi.adapters.metrics_source import GitHubMetricsSource
    from vidhi.services.run_step import AGENT_SLUG_VARIABLE, approvers, client_for, trusted_accounts

    try:
        project = load_project(Path.cwd())
    except ProjectConfigError as error:
        print(error, file=sys.stderr)
        sys.exit(1)
    try:
        # approvers() refuses a bot login: trusting one as the owner would let an App judge.
        owners = approvers(project)
    except ValueError as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    if not owners:
        print(
            f"Set {project.owner_variable} to the approvers' GitHub logins, separated by commas: "
            "only their decisions judge findings.",
            file=sys.stderr,
        )
        sys.exit(2)
    if not os.environ.get(AGENT_SLUG_VARIABLE):
        # Without it the agent App's run records and summaries would all be ignored, and the
        # output would quietly show no AI work at all.
        print(
            f"Set {AGENT_SLUG_VARIABLE} to the agent App's slug: only its records are trusted "
            f"by {command}.",
            file=sys.stderr,
        )
        sys.exit(2)
    try:
        trusted = trusted_accounts(project)
    except ValueError as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    return project, owners, trusted, GitHubMetricsSource(client_for(project))


def main() -> None:
    """Console entry point `harness-metrics`: needs a token, the approvers' logins and the agent
    App's slug (command_setup), then writes `.harness/metrics/prs.csv`. Exit 0 ok, 1 failed,
    2 setup missing."""
    project, owners, trusted, source = command_setup("harness-metrics")
    out = project.root / ".harness" / "metrics" / "prs.csv"
    sys.exit(run_metrics(source, project=project, approvers=owners, trusted=trusted, out=out))
