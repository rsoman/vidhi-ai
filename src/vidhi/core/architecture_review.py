"""The architecture review's rules: its report format, how a report is checked, which source files
count, and when a reminder is due.

Why pure functions: a review costs a whole run of Claude, and what the owner reads must be as
reliable as what they paid for. So the report has a fixed shape that the harness checks, and the
checks run on plain text without GitHub or Claude.

A report is Markdown in sections (`## Verdict`, `## Coverage`, ...). The findings are
`### A1: title` blocks of `- Key: value` lines. The harness does not judge whether a finding
is right (the owner does); it checks that the report is complete, consistent and honest about what
it did not read.
"""

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from vidhi.core.commands import owner_command_pattern
from vidhi.core.paths import matches

# Files that count as source code: the review reads every one of them. Documents, lock files, data
# and key files are left out (a key file is also one no role may read).
SOURCE_SUFFIXES = frozenset(
    {
        ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".cs",
        ".rb", ".php", ".swift", ".sh", ".sql", ".css", ".scss", ".vue", ".svelte",
    }
)  # fmt: skip

DRAFT_KIND = "architecture-report"
DRAFT_MARKER = "<!-- harness-architecture-report v1 project={project} -->"
REVIEW_KIND = "architecture-review"
REMINDER_KIND = "architecture-reminder"
RAISED_KIND = "architecture-raised"

IMPACTS = ("high", "medium", "low")
CONFIDENCES = ("high", "medium", "low")
FIELDS = ("Impact", "Files", "Breaks", "Evidence", "Confidence", "Cost", "Status")
# A verdict is one or two sentences; counting sentences by punctuation breaks on file names and
# versions, so the check is on size: roughly two sentences fit in this.
VERDICT_LIMIT = 400
KEEP_MAX = 5
MISSING_PAGE = "Missing architecture page"

SECTION = re.compile(r"^##\s+(.+?)\s*$")
FINDING = re.compile(r"^###\s+(A\d+):\s*(.*)$")
FIELD = re.compile(r"^-\s+([A-Za-z]+):\s*(.*)$")
READ_LINE = re.compile(r"Read\s+(\d+)\s+of\s+(\d+)\s+source files", re.IGNORECASE)
NOT_READ = re.compile(r"^Not read:\s*(.*)$", re.IGNORECASE | re.MULTILINE)
SINCE_LINE = re.compile(r"^-\s+(A\d+):\s*(fixed|still open)\b", re.IGNORECASE | re.MULTILINE)
RAISE_LINE = re.compile(r"^/raise\b(.*)$")
FINDING_ID = re.compile(r"A\d+")


@dataclass(frozen=True)
class FindingBlock:
    """One finding as written: its id, title, its `- Key: value` lines and its whole text."""

    id: str
    title: str
    fields: dict[str, str]
    text: str


@dataclass(frozen=True)
class Report:
    """A report cut into its sections (heading to text) and its findings, in order."""

    sections: dict[str, str]
    findings: tuple[FindingBlock, ...]


@dataclass(frozen=True)
class Expect:
    """What the harness knows before it reads a report.

    total and files are the source files it counted; has_page says whether the project has an
    architecture page; previous are the finding ids of the last complete report, "" when none.
    """

    total: int
    files: frozenset[str]
    has_page: bool
    previous: tuple[str, ...]


def source_files(tracked: list[str], secrets: tuple[str, ...] = ()) -> list[str]:
    """The tracked files the review must read: code suffixes only, never a secret file.

    Why leave out secrets: no role may read them, so a count that included them could never be met.
    """
    return [
        path
        for path in tracked
        if PurePosixPath(path).suffix in SOURCE_SUFFIXES and matches(path, secrets) is None
    ]


def parse_report(text: str) -> Report:
    """Cut a report into sections and findings.

    How: walk the lines; a `## ` line opens a section, a `### A<n>: ` line inside "Findings" opens
    a finding, and every other line belongs to the one open now. Text before the first heading is
    ignored (the harness's marker lives there).
    """
    sections: dict[str, list[str]] = {}
    blocks: list[tuple[str, str, list[str]]] = []
    current: list[str] | None = None
    for line in text.splitlines():
        heading, finding = SECTION.match(line), FINDING.match(line)
        if heading:
            current = sections.setdefault(heading.group(1).strip(), [])
        elif finding and current is not None:
            blocks.append((finding.group(1), finding.group(2).strip(), [line]))
            current = blocks[-1][2]
        elif current is not None:
            current.append(line)
    findings = tuple(_finding(*block) for block in blocks)
    return Report({name: "\n".join(lines).strip() for name, lines in sections.items()}, findings)


def _finding(finding_id: str, title: str, lines: list[str]) -> FindingBlock:
    """A finding block: its `- Key: value` lines read into fields, keys case-insensitive."""
    fields: dict[str, str] = {}
    for line in lines[1:]:
        match = FIELD.match(line)
        if match:
            fields[match.group(1).capitalize()] = match.group(2).strip()
    return FindingBlock(finding_id, title, fields, "\n".join(lines).rstrip())


def drop_unevidenced(text: str) -> tuple[str, list[str]]:
    """The report without the findings that give no evidence, and the ids dropped.

    Why drop and not fail: one weak finding must not throw away a paid run. Ids are not renumbered,
    so a later review can still point at "A3".
    """
    dropped = [f.id for f in parse_report(text).findings if not f.fields.get("Evidence")]
    kept = text
    for finding in parse_report(text).findings:
        if finding.id in dropped:
            kept = kept.replace(finding.text, "", 1)
    return re.sub(r"\n{3,}", "\n\n", kept), dropped


def check_report(report: Report, expect: Expect) -> list[str]:
    """Everything wrong with the report, as plain sentences; an empty list means it is complete.

    How: one small check per part of the report, each adding its own problems.
    """
    problems = [
        *_verdict(report),
        *_coverage(report, expect),
        *_present(report, "Checks"),
        *_parts(report),
        *_findings(report, expect),
        *_keep(report),
        *_since(report, expect),
    ]
    return problems


def _present(report: Report, name: str) -> list[str]:
    """A problem when the section is missing or empty."""
    return [] if report.sections.get(name) else [f"The {name} section is missing or empty."]


def _verdict(report: Report) -> list[str]:
    """A verdict of one or two sentences: present, and not longer than VERDICT_LIMIT."""
    text = report.sections.get("Verdict", "")
    if not text:
        return ["The Verdict section is missing or empty."]
    if len(text) > VERDICT_LIMIT or len(text.splitlines()) > 3:
        return ["The Verdict is longer than one or two sentences."]
    return []


def _coverage(report: Report, expect: Expect) -> list[str]:
    """The read count must match the harness's file count, and the unread names must add up.

    Why: the report may never claim the whole codebase was read when it was not.
    """
    text = report.sections.get("Coverage", "")
    found = READ_LINE.search(text)
    if not found:
        return ["The Coverage section must say 'Read N of M source files.'."]
    read, total = int(found.group(1)), int(found.group(2))
    if total != expect.total:
        return [f"Coverage says {total} source files; the project has {expect.total}."]
    listed = NOT_READ.search(text)
    names = [n.strip() for n in listed.group(1).split(",") if n.strip()] if listed else []
    if read < total and not names:
        return ["Coverage reads fewer files than there are but has no 'Not read:' list."]
    unknown = [n for n in names if n not in expect.files]
    problems = [f"'Not read' names a file that is not a source file: {n}." for n in unknown]
    if read + len(names) != total:
        problems.append("Coverage: the files read and the files not read do not add up.")
    return problems


def _parts(report: Report) -> list[str]:
    """The Parts table: each row has a purpose, a layer and a yes or no for mixing layers."""
    text = report.sections.get("Parts", "")
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.strip().startswith("|")
    ][2:]
    if not rows:
        return ["The Parts section has no table rows."]
    problems: list[str] = []
    for row in rows:
        cells = [*row, "", "", "", ""]
        part, purpose, layer, mixed = cells[:4]
        if not purpose:
            problems.append(f"Part {part} has no purpose.")
        if not layer:
            problems.append(f"Part {part} has no layer.")
        if mixed.lower() not in ("yes", "no"):
            problems.append(f"Part {part}: Mixed must be yes or no.")
    return problems


def _findings(report: Report, expect: Expect) -> list[str]:
    """Each finding has every field, a known impact and confidence; they are ranked biggest first;
    a project with no architecture page leads with that finding and a draft page."""
    problems: list[str] = []
    ranks: list[int] = []
    for finding in report.findings:
        problems += _finding_problems(finding)
        impact = finding.fields.get("Impact", "").lower()
        if impact in IMPACTS:
            ranks.append(IMPACTS.index(impact))
    if ranks != sorted(ranks):
        problems.append("The findings are not ranked: Impact must not rise down the list.")
    if not expect.has_page:
        problems += _page_problems(report)
    return problems


def _finding_problems(finding: FindingBlock) -> list[str]:
    """What one finding lacks: a field, or a value from the allowed words."""
    problems = [f"{finding.id} has no {name}." for name in FIELDS if not finding.fields.get(name)]
    impact = finding.fields.get("Impact", "").lower()
    if impact and impact not in IMPACTS:
        problems.append(f"{finding.id}: Impact must be high, medium or low.")
    confidence = finding.fields.get("Confidence", "").lower()
    if confidence and confidence not in CONFIDENCES:
        problems.append(f"{finding.id}: Confidence must be high, medium or low.")
    return problems


def _page_problems(report: Report) -> list[str]:
    """No architecture page: the first finding says so, and a draft of the page follows."""
    problems: list[str] = []
    if not report.findings or not report.findings[0].title.startswith(MISSING_PAGE):
        problems.append(
            f"The project has no architecture page: the first finding must be '{MISSING_PAGE}'."
        )
    if not report.sections.get("Draft architecture page"):
        problems.append("The Draft architecture page section is missing or empty.")
    return problems


def _keep(report: Report) -> list[str]:
    """One to KEEP_MAX bullets of what to keep."""
    bullets = [
        line for line in report.sections.get("Keep", "").splitlines() if line.startswith("-")
    ]
    if not 1 <= len(bullets) <= KEEP_MAX:
        return [f"The Keep section needs 1 to {KEEP_MAX} bullets."]
    return []


def _since(report: Report, expect: Expect) -> list[str]:
    """From the second review: every earlier finding is fixed or still open, every finding has a
    status of new or still open."""
    if not expect.previous:
        return []
    text = report.sections.get("Since the last review", "")
    if not text:
        return ["The Since the last review section is missing."]
    named = {m.group(1) for m in SINCE_LINE.finditer(text)}
    problems = [
        f"Since the last review does not say what happened to {i}."
        for i in expect.previous
        if i not in named
    ]
    for finding in report.findings:
        status = finding.fields.get("Status", "").lower()
        if not status.startswith(("new", "still open")):
            problems.append(f"{finding.id}: Status must be new or still open.")
    return problems


def review_marker(
    project: str, state: str, *, files: int | None = None, previous: int | None = None
) -> str:
    """The machine-readable first line of a report issue (previous: the earlier report's number)."""
    extra = (f" files={files}" if files is not None else "") + (
        f" previous={previous}" if previous is not None else ""
    )
    return f"<!-- harness-{REVIEW_KIND} v1 project={project} state={state}{extra} -->"


def final_body(
    project: str, text: str, *, total: int, previous: int | None, dropped: list[str]
) -> str:
    """The finished report as the issue body: marker, the report, and what was dropped."""
    body = f"{review_marker(project, 'complete', files=total, previous=previous)}\n{text.strip()}\n"
    if dropped:
        body += f"\nLeft out for giving no evidence: {', '.join(dropped)}.\n"
    return body


def unfinished_body(project: str, reason: str) -> str:
    """The issue body of a review that did not finish: what happened, and no findings."""
    return (
        f"{review_marker(project, 'unfinished')}\n"
        f"The architecture review did not finish: {reason}\n\n"
        "No report was posted. Start another review when the cause is fixed.\n"
    )


def parse_raise(body: str) -> tuple[str, ...] | None:
    """The finding ids of a `/raise A2 A5` comment, () when none are named, None when the first
    line is not that command (a command inside a sentence does nothing)."""
    lines = body.strip().splitlines()
    match = RAISE_LINE.match(lines[0].strip()) if lines else None
    if match is None or (match.group(1) and not match.group(1)[0].isspace()):
        return None
    return tuple(FINDING_ID.findall(match.group(1)))


def quote_finding(text: str) -> str:
    """A finding's text made safe to repeat in a new issue.

    Why: findings come from an agent that read code, which may hold text meant to steer it. Quoted
    as they are, one could notify people (`@name`), link issues (`#12`), forge a harness marker or
    spell an approver command. A zero-width space breaks each of them without changing how it reads.
    """
    text = text.replace("<!--", "<!​--")
    text = re.sub(r"@(?=\w)", "@​", text)
    text = re.sub(r"#(?=\d)", "#​", text)
    return owner_command_pattern().sub(lambda m: m.group(0)[0] + "​" + m.group(0)[1:], text)


def reminder_due(rank: int, every: int) -> bool:
    """Whether the PR that is number `rank` among those merged since the last review is a multiple
    of `every`. Ranks start at 1; 0 means the PR is not among them."""
    return rank > 0 and rank % every == 0


def release_due(*, last_review: str | None, last_release: str | None) -> bool:
    """Whether a release being prepared needs a review first.

    A review is due when none ran since the previous release (times are ISO 8601 in UTC, so they
    compare as text). With no review ever, one is due; with no earlier release, any review counts.
    """
    if last_review is None:
        return True
    return last_release is not None and last_review < last_release
