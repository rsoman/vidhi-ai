"""The rules of the acceptance-criteria coverage check: read a spec's criteria, read the tags on
scenarios, and compare them.

The check proves one thing: every criterion of a spec has at least one scenario tagged with it,
and no scenario carries a criterion tag the spec does not have. It does not prove that a scenario
really tests its criterion; the lead engineer's test review judges that.

Words used here: a "criterion" is one `- **ACn** text` bullet under the spec's "Acceptance
criteria" heading. A "scenario" is one Scenario, Example or Scenario Outline in a `.feature`
file. A scenario "belongs" to spec NNN when it, or the Rule or Feature above it, carries the tag
`@spec-NNN`.

This module only reads text it is given. Reading feature files is in vidhi.core.feature_tags;
finding the files, and git, are in vidhi.services.ac_coverage.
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
    """The criteria under the spec's "Acceptance criteria" heading, in spec order.

    Why only that section: a spec mentions criteria elsewhere (goal, decisions), and those are not
    criteria.

    How: _section cuts out the lines under the heading; _bullets groups them into one entry per
    bullet, joining a bullet's indented continuation lines; the exclusion mark, if the text has
    one with a reason after it, takes the criterion out of the check.
    """
    criteria: list[Criterion] = []
    for number, words in _bullets(_section(text)):
        joined = " ".join(words)
        mark = EXCLUSION.search(joined)
        criteria.append(Criterion(number, joined, mark.group(1).strip() if mark else ""))
    return criteria


def _section(text: str) -> list[str]:
    """The lines under the criteria heading, up to the next heading of the same or a higher level.

    No heading gives no lines.
    """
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
    """(criterion number, its words) for each criterion bullet.

    How: a bullet line starts a new entry; an indented line that is not blank continues the entry
    before it; a blank line, or any other line, ends it, so later indented text is not part of it.
    """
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
    """Compare the spec's criteria with the criterion tags of the scenarios that belong to it.

    How:
    1. a spec with no criteria, or with one criterion number twice, fails at once;
    2. only scenarios that belong to this spec count, so another spec's `@AC1` never covers
       criterion of the same number and never counts as a wrong tag here;
    3. a criterion tag the spec does not have, or one that only looks like a criterion tag, is a
       wrong tag, named with its file, line and scenario;
    4. a criterion with no scenario and no exclusion is missing, named with its text;
    5. nothing missing and nothing wrong passes, with each criterion and its number of scenarios
       (or "excluded" and the reason). Every message ends with HONEST.

    approved is the same spec's criteria as the owner approved them (the base branch's copy), or
    None when there is none to compare with. An exclusion that is new or has another reason is
    flagged in the list and in a failure message, and never changes whether the check passes.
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
    """How many scenarios cover each known criterion, and the wrong tags as message lines.

    A scenario counts once for a criterion however often it repeats the tag. A wrong tag is a
    criterion tag for a number the spec does not have, or a tag that looks like one but is not
    written exactly @ACn.
    """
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
    """What the owner has not approved about an exclusion, or "" when there is nothing to flag.

    Why: the owner approves the spec, exclusions included, before any test exists. An exclusion
    that appears later, or gets another reason, is the owner's to notice.

    How: only the parsed exclusions are compared with the approved copy, never the spec's wording,
    so a reason that claims "approved earlier" changes nothing. No approved copy (the spec is new,
    or the check runs by hand) means no flag. A criterion the approved spec did not exclude, or did
    not have, is "new in this PR"; one excluded for another reason is "changed in this PR" and
    shows the old reason.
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
