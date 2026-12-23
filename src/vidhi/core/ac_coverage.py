"""Checks that each criterion of a spec has a tagged scenario. It only reads text it is given, and
does not judge whether a scenario really tests its criterion.
"""

import re
from collections import Counter
from dataclasses import dataclass

from vidhi.core.feature_tags import Scenario

# A spec file: specs/NNN-name.md with a leading number; _template.md and others are not specs.
SPEC_FILE = re.compile(r"^specs/(\d+)-[^/]+\.md$")
# The criteria section's heading, any level from two hashes down, any case.
CRITERIA_HEADING = re.compile(r"^(#{2,6})\s+acceptance criteria\s*$", re.IGNORECASE)
# Any Markdown heading; its hashes give its level.
HEADING = re.compile(r"^(#{1,6})\s")
# One criterion bullet: "- **AC3** text" (a star works as the bullet too).
CRITERION = re.compile(r"^[-*]\s+\*\*AC(\d+)\*\*\s*(.*)$")
# The mark that takes a criterion out of the check, with optional emphasis around the words. The
# reason is everything after it.
EXCLUSION = re.compile(r"[*_]{0,2}not testable by a scenario:[*_]{0,2}\s*(.*)$", re.IGNORECASE)
# A criterion tag exactly as the engineer writes it: @AC3.
AC_TAG = re.compile(r"@AC(\d+)")
# A tag that looks like a criterion tag but may be a typo (@ac3, @AC3a): it is checked too, so a
# typo is named instead of being skipped.
AC_LIKE = re.compile(r"@ac\d", re.IGNORECASE)
# The sentence every result ends with: what a pass proves and what it leaves to the test review.
HONEST = (
    "This check proves only that each criterion has at least one scenario tagged with it; "
    "the test review judges whether each scenario really tests it."
)


@dataclass(frozen=True)
class CoverageResult:
    """The check's verdict and the Markdown message shown on the PR and in the log."""

    passed: bool
    message: str


@dataclass(frozen=True)
class Criterion:
    """One criterion of the spec: its number, its text on one line, and the reason it is left out
    of the check ("" when it needs a scenario)."""

    number: int
    text: str
    excluded: str


def read_criteria(text: str) -> list[Criterion]:
    """The criteria listed under the spec's "Acceptance criteria" heading, in order. A criterion
    marked as excluded, with a reason, is noted as such.
    """
    criteria: list[Criterion] = []
    for number, words in _bullets(_section(text)):
        joined = " ".join(words)
        mark = EXCLUSION.search(joined)
        criteria.append(Criterion(number, joined, mark.group(1).strip() if mark else ""))
    return criteria


def criterion_blocks(text: str) -> dict[int, str]:
    """Each criterion's whole text by number: its bullet and every line up to the next one."""
    blocks: dict[int, list[str]] = {}
    current: list[str] | None = None
    for line in _section(text):
        bullet = CRITERION.match(line)
        if bullet:
            current = blocks.setdefault(int(bullet.group(1)), [])
            current.append(bullet.group(2))
        elif current is not None:
            current.append(line)
    return {number: "\n".join(lines) for number, lines in blocks.items()}


def _section(text: str) -> list[str]:
    """The lines under the criteria heading, up to the next heading at that level or higher."""
    lines = text.splitlines()
    for start, line in enumerate(lines):
        found = CRITERIA_HEADING.match(line)
        if found:
            return _until_heading(lines[start + 1 :], len(found.group(1)))
    return []


def _until_heading(lines: list[str], level: int) -> list[str]:
    """The lines before the first heading whose level is `level` or higher up (fewer hashes)."""
    kept: list[str] = []
    for line in lines:
        heading = HEADING.match(line)
        if heading and len(heading.group(1)) <= level:
            break
        kept.append(line)
    return kept


def _bullets(lines: list[str]) -> list[tuple[int, list[str]]]:
    """The number and words of each criterion bullet. Indented lines below a bullet belong to it."""
    entries: list[tuple[int, list[str]]] = []
    open_entry = False
    for line in lines:
        bullet = CRITERION.match(line)
        if bullet:
            entries.append((int(bullet.group(1)), [bullet.group(2).strip()]))
            open_entry = True
        elif open_entry and line.startswith((" ", "\t")) and line.strip():
            entries[-1][1].append(line.strip())
        else:
            open_entry = False
    return [(number, [word for word in words if word]) for number, words in entries]


def failed(text: str) -> CoverageResult:
    """A failed result whose message ends with the sentence that says what a check proves."""
    return CoverageResult(False, f"{text}\n\n{HONEST}")


def compare(
    spec: str,
    criteria: list[Criterion],
    scenarios: list[Scenario],
    number: int,
    *,
    approved: list[Criterion] | None = None,
) -> CoverageResult:
    """Compare a spec's criteria with its scenarios' tags and report missing or wrong ones. approved
    is the owner's approved copy of the criteria, used to point out new or changed exclusions.
    """
    problem = _spec_problem(spec, criteria)
    if problem:
        return failed(problem)
    counts, wrong = _tally(
        [s for s in scenarios if number in s.specs], {c.number for c in criteria}
    )
    missing = [f"- AC{c.number}: {c.text}" for c in criteria if _is_missing(c, counts)]
    label = f"spec {number:03d} ({spec})"
    flagged = [f"- AC{c.number}: {flag}" for c in criteria if (flag := _flag(c, approved))]
    if missing or wrong:
        return failed(_gaps(label, number, missing, wrong, flagged))
    rows = [_row(c, counts, approved) for c in criteria]
    table = "\n".join(["| Criterion | Scenarios |", "|---|---|", *rows])
    heading = f"AC coverage for {label}: every criterion has a tagged scenario."
    return CoverageResult(True, f"{heading}\n\n{table}\n\n{HONEST}")


def _spec_problem(spec: str, criteria: list[Criterion]) -> str:
    """Why the spec cannot be checked (no criteria, or a number used twice), or "" if it can."""
    if not criteria:
        return f"Spec {spec} has no criteria (no `- **ACn**` bullets under its heading)."
    twice = sorted(n for n, seen in Counter(c.number for c in criteria).items() if seen > 1)
    if twice:
        names = ", ".join(f"AC{n}" for n in twice)
        return f"Spec {spec} lists {names} twice; each criterion needs its own number."
    return ""


def _tally(scenarios: list[Scenario], known: set[int]) -> tuple[Counter[int], list[str]]:
    """Count the scenarios for each criterion, and list the tags that name no criterion."""
    counts: Counter[int] = Counter()
    wrong: list[str] = []
    for scenario in scenarios:
        covered: set[int] = set()
        for tag in scenario.tags:
            exact = AC_TAG.fullmatch(tag)
            if exact and int(exact.group(1)) in known:
                covered.add(int(exact.group(1)))
            elif exact or AC_LIKE.match(tag):
                where = f'{scenario.path}:{scenario.line}, scenario "{scenario.name}"'
                wrong.append(f"- {where}: `{tag}`")
        counts.update(covered)
    return counts, wrong


def _is_missing(criterion: Criterion, counts: Counter[int]) -> bool:
    """True when the criterion needs a scenario (it is not excluded) and has none."""
    return not criterion.excluded and counts[criterion.number] == 0


def _flag(criterion: Criterion, approved: list[Criterion] | None) -> str:
    """A warning when an exclusion is new or has another reason since the owner approved it, else
    "".
    """
    if approved is None or not criterion.excluded:
        return ""
    before = next((c for c in approved if c.number == criterion.number), None)
    if before is None or not before.excluded:
        return "new in this PR"
    if before.excluded != criterion.excluded:
        return f"changed in this PR, was: {before.excluded}"
    return ""


def _row(criterion: Criterion, counts: Counter[int], approved: list[Criterion] | None) -> str:
    """One row of the coverage list: the criterion and its scenario count, or its exclusion with
    its reason and, when the owner has not approved it yet, the flag."""
    if criterion.excluded:
        flag = _flag(criterion, approved)
        note = f" ({flag})" if flag else ""
        return f"| AC{criterion.number} | excluded: {criterion.excluded}{note} |"
    return f"| AC{criterion.number} | {counts[criterion.number]} |"


def _gaps(label: str, number: int, missing: list[str], wrong: list[str], flagged: list[str]) -> str:
    """The failure message: what is missing and which tags are wrong, any flagged exclusions, and
    how scenarios are matched to the spec, so the engineer knows what to fix."""
    parts = [f"AC coverage check failed for {label}."]
    if missing:
        parts += ["Criteria with no tagged scenario:", "\n".join(missing)]
    if wrong:
        parts += ["Tags the spec does not have:", "\n".join(wrong)]
    if flagged:
        parts += ["Exclusions new or changed in this PR:", "\n".join(flagged)]
    parts.append(
        f"Only scenarios tagged `@spec-{number:03d}` (on the scenario, its Rule or its Feature) "
        "count, and only `@ACn` tags on the scenario itself or its Examples."
    )
    return "\n\n".join(parts)
