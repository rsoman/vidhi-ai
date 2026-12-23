"""Finds layout problems in a spec before the owner approves it. It only reads text it is given."""

import re
from collections import Counter
from dataclasses import dataclass

from vidhi.core.ac_coverage import CRITERIA_HEADING, CRITERION, HEADING

# The sections every spec has, as in the spec template, in lower case.
REQUIRED_SECTIONS = (
    "goal",
    "out of scope",
    "journeys",
    "assumptions",
    "acceptance criteria",
    "decisions",
)
# A second-level heading, which is how a spec names its sections.
SECTION = re.compile(r"^##\s+(.+?)\s*$")
# A filled plan-review line: "needed" or "not needed", never the template's "needed | not needed".
PLAN_REVIEW = re.compile(r"^-\s+\*\*Plan review:\*\*\s+(?:not )?needed\b(?!\s*\|)")
# Something that looks like a criterion at the start of an unindented line: "- AC3", "**AC 3**",
# "3. **AC3**". Only checked when the line is not already a well-formed criterion.
LOOKS_LIKE_CRITERION = re.compile(r"^(?:[-*]|\d+\.)?\s*\**\s*AC\s*\d+", re.IGNORECASE)
# Words that leave a decision open. Case is ignored, except for TBD and TODO, which only count in
# capitals so that a spec about a to-do list is not caught.
OPEN_WORDS = re.compile(r"decision needed|open question|to be decided", re.IGNORECASE)
OPEN_CAPITALS = re.compile(r"\b(?:TBD|TODO)\b")
EM_DASH = "\u2014"
# A spec with more criteria than this is too big to review as one.
MAX_CRITERIA = 12
# Words that mean nothing without a number or exact text next to them.
VAGUE_WORDS = re.compile(r"\b(fast|clear|easy|properly)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Problem:
    """One problem in a spec. key names what it is about, so it can be matched even if its line
    moves.
    """

    line: int
    kind: str
    key: str
    what: str
    fix: str


@dataclass(frozen=True)
class SpecCheckResult:
    """The check's verdict and the text printed for it."""

    passed: bool
    message: str


@dataclass(frozen=True)
class Entry:
    """One well-formed criterion: its number, the line it starts on and its text on one line."""

    number: int
    line: int
    text: str


def find_problems(text: str) -> list[Problem]:
    """Every layout problem in a spec, in line order."""
    lines = text.splitlines()
    entries, misshapen = criteria_entries(lines)
    problems = [
        *_missing_sections(lines),
        *_plan_review(lines),
        *_numbering(entries),
        *misshapen,
        *_sources(entries),
        *_open_decisions(lines),
        *_em_dashes(lines),
    ]
    return sorted(problems, key=lambda problem: problem.line)


def find_warnings(text: str) -> list[Problem]:
    """Things that need a person's judgement, such as too many criteria or a vague word. They never
    fail the check.
    """
    entries, _ = criteria_entries(text.splitlines())
    warnings: list[Problem] = []
    if len(entries) > MAX_CRITERIA:
        warnings.append(
            Problem(
                entries[MAX_CRITERIA].line,
                "size",
                "size",
                f"The spec has {len(entries)} criteria, more than {MAX_CRITERIA}.",
                "Split it into smaller specs, or say in Decisions why it stays whole.",
            )
        )
    for entry in entries:
        # The source at the end, such as (issue #12), has numbers that say nothing about the words.
        words = entry.text.rpartition("(")[0] or entry.text
        vague = VAGUE_WORDS.search(words)
        if vague and not any(char.isdigit() for char in words):
            warnings.append(
                Problem(
                    entry.line,
                    "vague",
                    f"AC{entry.number}",
                    f'AC{entry.number} uses "{vague.group(1).lower()}" with no number.',
                    "Say how fast, how clear or how easy, with a number or the exact text.",
                )
            )
    return sorted(warnings, key=lambda warning: warning.line)


def new_problems(before: list[Problem], after: list[Problem]) -> list[Problem]:
    """Problems the PR added, leaving out those the spec already had."""
    # Matched by what the problem is about, not by line number, so moved lines do not look new.
    left = Counter((problem.kind, problem.key) for problem in before)
    kept: list[Problem] = []
    for problem in after:
        if left[(problem.kind, problem.key)] > 0:
            left[(problem.kind, problem.key)] -= 1
        else:
            kept.append(problem)
    return kept


def report(path: str, problems: list[Problem]) -> list[str]:
    """One printed line per problem: `path:line: what is wrong. What to change.`"""
    return [f"{path}:{problem.line}: {problem.what} {problem.fix}" for problem in problems]


def _missing_sections(lines: list[str]) -> list[Problem]:
    """A problem at line 1 for each required section the spec has no heading for."""
    present = {match.group(1).lower() for line in lines if (match := SECTION.match(line))}
    return [
        Problem(
            1,
            "section",
            name,
            f'The "{name.capitalize()}" section is missing.',
            f'Add a "## {name.capitalize()}" section, as in the spec template.',
        )
        for name in REQUIRED_SECTIONS
        if name not in present
    ]


def _plan_review(lines: list[str]) -> list[Problem]:
    """A problem at line 1 when no line says whether the spec needs a plan review."""
    if any(PLAN_REVIEW.match(line) for line in lines):
        return []
    return [
        Problem(
            1,
            "plan review",
            "plan review",
            "The spec does not say whether it needs a plan review.",
            'Add the header line "- **Plan review:** needed" or "- **Plan review:** not needed".',
        )
    ]


def criteria_entries(lines: list[str]) -> tuple[list[Entry], list[Problem]]:
    """The well-formed criteria of a spec, and a problem for each badly formed one."""
    start, level = _criteria_heading(lines)
    entries: list[Entry] = []
    misshapen: list[Problem] = []
    if start < 0:
        return entries, misshapen
    words: list[str] = []
    for index in range(start + 1, len(lines)):
        line = lines[index]
        heading = HEADING.match(line)
        if heading and len(heading.group(1)) <= level:
            break
        bullet = CRITERION.match(line)
        if bullet:
            words = [bullet.group(2).strip()]
            entries.append(Entry(int(bullet.group(1)), index + 1, ""))
        elif words and line.startswith((" ", "\t")) and line.strip():
            words.append(line.strip())
        else:
            words = []
            if LOOKS_LIKE_CRITERION.match(line):
                misshapen.append(_misshapen(index + 1, line))
        if words and entries:
            last = entries[-1]
            entries[-1] = Entry(last.number, last.line, " ".join(w for w in words if w))
    return entries, misshapen


def _criteria_heading(lines: list[str]) -> tuple[int, int]:
    """The index of the criteria heading and its level, or (-1, 0) when there is none."""
    for index, line in enumerate(lines):
        found = CRITERIA_HEADING.match(line)
        if found:
            return index, len(found.group(1))
    return -1, 0


def _misshapen(line_number: int, line: str) -> Problem:
    """The problem for a line that looks like a criterion but is not in the standard form."""
    return Problem(
        line_number,
        "form",
        line.strip(),
        "This criterion is not in the standard form, so the coverage check cannot read it.",
        'Write it as "- **AC3** text (source)".',
    )


def _numbering(entries: list[Entry]) -> list[Problem]:
    """A problem for each criterion whose number is not the next one: 1, 2, 3 in order."""
    return [
        Problem(
            entry.line,
            "numbering",
            f"AC{entry.number}",
            f"AC{entry.number} is out of order: criteria are numbered 1, 2, 3 without gaps or "
            "repeats.",
            f"Number it AC{expected}.",
        )
        for expected, entry in enumerate(entries, start=1)
        if entry.number != expected
    ]


def _sources(entries: list[Entry]) -> list[Problem]:
    """A problem for each criterion whose text does not end with its source in brackets."""
    return [
        Problem(
            entry.line,
            "source",
            f"AC{entry.number}",
            f"AC{entry.number} names no source.",
            "End the criterion with its source in brackets, such as (issue #12).",
        )
        for entry in entries
        if not (entry.text.endswith(")") and "(" in entry.text)
    ]


def _open_decisions(lines: list[str]) -> list[Problem]:
    """A problem for each line that leaves a decision open."""
    return [
        Problem(
            number,
            "open decision",
            line.strip(),
            "A decision is still open here.",
            "Ask the owner before the spec PR, then write the answer and its source.",
        )
        for number, line in enumerate(lines, start=1)
        if OPEN_WORDS.search(line) or OPEN_CAPITALS.search(line)
    ]


def _em_dashes(lines: list[str]) -> list[Problem]:
    """A problem for each line with an em dash."""
    return [
        Problem(
            number,
            "em dash",
            line.strip(),
            "This line has an em dash.",
            "Use a comma, colon, full stop or brackets instead.",
        )
        for number, line in enumerate(lines, start=1)
        if EM_DASH in line
    ]
