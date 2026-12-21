"""The architecture report's format and the checks on it.

A report is Markdown in sections (`## Verdict`, `## Coverage`, ...). The findings are
`### A1: title` blocks of `- Key: value` lines. The harness does not judge whether a finding is
right (the owner does); it checks that the report is complete, consistent and honest about what it
did not read. Pure text in, problems out: no GitHub and no Claude.
"""

import re
from dataclasses import dataclass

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
FILES_READ = re.compile(r"^Files read:\s*(.*)$", re.IGNORECASE | re.MULTILINE)
SINCE_LINE = re.compile(r"^-\s+(A\d+):\s*(fixed|still open)\b", re.IGNORECASE | re.MULTILINE)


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


def parse_report(text: str) -> Report:
    """Cut a report into sections and findings.

    How: walk the lines; a `## ` line opens a section, a `### A<n>: ` line inside "Findings" opens
    a finding (the same line elsewhere, say in a draft page, is plain text), and every other line
    belongs to the one open now. Text before the first heading is
    ignored (the harness's marker lives there).
    """
    sections: dict[str, list[str]] = {}
    blocks: list[tuple[str, str, list[str]]] = []
    current: list[str] | None = None
    name = ""
    for line in text.splitlines():
        heading, finding = SECTION.match(line), FINDING.match(line)
        if heading:
            name = heading.group(1).strip()
            current = sections.setdefault(name, [])
        elif finding and current is not None and name == "Findings":
            blocks.append((finding.group(1), finding.group(2).strip(), [line]))
            current = blocks[-1][2]
        elif current is not None:
            current.append(line)
    findings = tuple(_finding(*block) for block in blocks)
    return Report({name: "\n".join(lines).strip() for name, lines in sections.items()}, findings)


def _finding(finding_id: str, title: str, lines: list[str]) -> FindingBlock:
    """A finding block: its `- Key: value` lines read into fields, keys case-insensitive."""
    fields: dict[str, str] = {}
    key = ""
    for line in lines[1:]:
        match = FIELD.match(line)
        if match:
            key = match.group(1).capitalize()
            fields[key] = match.group(2).strip()
        elif key and line[:1] in (" ", "\t") and line.strip():
            # A value may go on in indented lines, for example a nested list of evidence.
            fields[key] = f"{fields[key]} {line.strip()}".strip()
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
    """A problem when the verdict is missing or empty. A long one is only a note (verdict_note)."""
    if not report.sections.get("Verdict", ""):
        return ["The Verdict section is missing or empty."]
    return []


def verdict_note(report: Report) -> str:
    """A note for the published report when the verdict is longer than asked, or ""."""
    text = report.sections.get("Verdict", "")
    if len(text) > VERDICT_LIMIT or len(text.splitlines()) > 3:
        return "Note from the harness: The verdict is longer than one or two sentences."
    return ""


def _coverage(report: Report, expect: Expect) -> list[str]:
    """The read count must match the harness's file count and the files the report names.

    Why: the report may never claim more of the codebase was read than it was.
    """
    text = report.sections.get("Coverage", "")
    found = READ_LINE.search(text)
    if not found:
        return ["The Coverage section must say 'Read N of M source files.'."]
    read, total = int(found.group(1)), int(found.group(2))
    if total != expect.total:
        return [f"Coverage says {total} source files; the project has {expect.total}."]
    names = _files_read(report)
    if names is None:
        if read < total:
            return ["Coverage reads fewer files than there are, so it needs a 'Files read:' line."]
        return []
    if names == ["all"]:
        return [] if read == total else [f"Coverage says 'Files read: all' but read {read}."]
    unknown = [name for name in dict.fromkeys(names) if name not in expect.files]
    problems = [f"'Files read' names something that is not a source file: {n}." for n in unknown]
    known = [name for name in names if name in expect.files]
    twice = [name for name in dict.fromkeys(known) if known.count(name) > 1]
    problems += [f"'Files read' names {name} twice." for name in twice]
    if len(set(known)) != read:
        problems.append(
            f"Coverage says {read} files were read, but 'Files read' names {len(set(known))}."
        )
    return problems


def _files_read(report: Report) -> list[str] | None:
    """The names on the 'Files read:' line, or None when there is no such line."""
    listed = FILES_READ.search(report.sections.get("Coverage", ""))
    if listed is None:
        return None
    return [name.strip() for name in listed.group(1).split(",") if name.strip()]


def files_not_read(report: Report, expect: Expect) -> list[str]:
    """The project's source files the report does not name as read, in sorted order."""
    names = _files_read(report)
    if names is None or names == ["all"]:
        return []
    return sorted(expect.files - set(names))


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
            problems.append(f"Part {part}: Mixed says '{mixed}'; write yes or no.")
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
