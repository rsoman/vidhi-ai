"""AC coverage check (spec 007, plan 007): every criterion of a spec has a tagged scenario.

    harness-ac-coverage --pr N --base SHA   (CI, in test-guard.yml)
    harness-ac-coverage --spec specs/NNN-name.md   (by hand)

The check compares the criteria of the spec a PR delivers with the `@ACn` tags on the scenarios
of that spec, and fails, naming each criterion with no scenario and each tag the spec does not
have. It proves only that a tag exists; the lead engineer's test review still judges whether each
scenario really tests its criterion (spec 002 AC11). It reads files and git, and writes nothing.

Words used here: a "criterion" is one `- **ACn** text` bullet under the spec's `## Acceptance
criteria` heading; a "scenario" is one Scenario (or Example, Scenario Outline, Scenario Template)
in a `.feature` file under the project's test paths; a scenario "belongs" to spec NNN when it, or
its Feature or Rule, is tagged `@spec-NNN`.
"""

import argparse
import os
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from vidhi.github import GitHub, GitHubError
from vidhi.paths import matches
from vidhi.project import Project, ProjectConfigError, load_project
from vidhi.runrecord import read_run_records

# Where specs live in every project (the product owner's area, skills/spec).
SPECS = "specs/"
# A spec file: specs/NNN-name.md with a leading number; _template.md and others are not specs.
SPEC_FILE = re.compile(r"^specs/(\d+)-[^/]+\.md$")
# The criteria section's heading, any level from ##, any case.
CRITERIA_HEADING = re.compile(r"^(#{2,6})\s+acceptance criteria\s*$", re.IGNORECASE)
# Any Markdown heading, to find where the criteria section ends.
HEADING = re.compile(r"^(#{1,6})\s")
# One criterion bullet: "- **AC3** text" (or "*" as the bullet).
CRITERION = re.compile(r"^[-*]\s+\*\*AC(\d+)\*\*\s*(.*)$")
# The exclusion mark inside a criterion's text, with optional emphasis around the words and the
# colon (spec 007 AC9). The reason is everything after it.
EXCLUSION = re.compile(r"[*_]{0,2}not testable by a scenario:[*_]{0,2}\s*(.*)$", re.IGNORECASE)
# A criterion tag exactly as the engineer writes it: @AC3.
AC_TAG = re.compile(r"@AC(\d+)")
# A tag that looks like a criterion tag (@ac3, @AC3a): checked, so a typo is named, not skipped.
AC_LIKE = re.compile(r"@ac\d", re.IGNORECASE)
# The tag that says which spec a scenario belongs to: @spec-007 (any case).
SPEC_TAG = re.compile(r"@spec-(\d+)", re.IGNORECASE)
# Gherkin keywords, English only. Tags before these lines belong to a scenario.
SCENARIO_KEYWORDS = ("Scenario Outline:", "Scenario Template:", "Scenario:", "Example:")
# Tags before these lines belong to the scenario outline above them.
EXAMPLES_KEYWORDS = ("Examples:", "Scenarios:")
# The sentence every result ends with: what a pass proves and what it does not (spec 007 AC11).
HONEST = (
    "This check proves only that each criterion has at least one scenario tagged with it; "
    "the test review judges whether each scenario really tests it."
)


@dataclass(frozen=True)
class CoverageResult:
    """The check's verdict and the Markdown message shown on the PR, in the log and summary."""

    passed: bool
    message: str


@dataclass(frozen=True)
class Criterion:
    """One criterion of the spec: its number, its text on one line, and the reason it is excluded
    from the check (spec 007 AC9), or "" when it needs a scenario."""

    number: int
    text: str
    excluded: str


@dataclass(frozen=True)
class Scenario:
    """One scenario: where it is (file and line of its keyword), its name, the specs it belongs to
    (its own and inherited spec tags) and its own tags (criterion tags count only from these)."""

    path: str
    line: int
    name: str
    specs: frozenset[int]
    tags: tuple[str, ...]


def read_criteria(text: str) -> list[Criterion]:
    """The criteria under the spec's `## Acceptance criteria` heading, in spec order.

    Why only that section: a spec mentions criteria elsewhere (goals, decisions), and those are
    not criteria.

    How:
    1. find the heading; the section ends at the next heading of the same or a higher level;
    2. a line matching CRITERION starts a criterion; an indented, non-empty line continues the
       one before it; any other line ends it;
    3. the text is joined with single spaces; EXCLUSION in it gives the reason, and only a
       non-empty reason excludes the criterion.
    """
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if CRITERIA_HEADING.match(line)), None)
    if start is None:
        return []
    level = len(CRITERIA_HEADING.match(lines[start]).group(1))  # type: ignore[union-attr]
    parts: list[tuple[int, list[str]]] = []
    for line in lines[start + 1 :]:
        heading = HEADING.match(line)
        if heading and len(heading.group(1)) <= level:
            break
        bullet = CRITERION.match(line)
        if bullet:
            parts.append((int(bullet.group(1)), [bullet.group(2)]))
        elif parts and line.startswith((" ", "\t")) and line.strip():
            parts[-1][1].append(line.strip())
        elif parts and not line.strip():
            # A blank line ends the bullet; a later indented line is not part of it.
            parts.append((-1, []))
    criteria: list[Criterion] = []
    for number, words in parts:
        if number < 0:
            continue
        joined = " ".join(word.strip() for word in words if word.strip())
        mark = EXCLUSION.search(joined)
        reason = mark.group(1).strip() if mark else ""
        criteria.append(Criterion(number, joined, reason))
    return criteria


def read_scenarios(text: str, path: str) -> list[Scenario]:
    """The scenarios of one feature file, with the tags that apply to each.

    Why a small reader of our own: only tags and keywords matter here, and a project may use any
    Gherkin runner (pytest-bdd, a TypeScript one), so the check cannot depend on one of them.

    How, line by line:
    1. inside a doc string (between two lines starting with three double quotes or three
       backticks) nothing counts, so `@AC3` or `Scenario:` in an example text is ignored;
    2. a line starting with "@" adds its tags (up to a "#" comment) to the pending tags; comment
       and blank lines keep them pending;
    3. Feature: and Rule: take the pending tags as inherited tags (a Rule replaces the previous
       Rule's); Background: drops them;
    4. a scenario keyword starts a scenario with the pending tags as its own, and the feature's
       and rule's tags inherited for its spec;
    5. Examples: adds the pending tags to the scenario above it (an outline's example rows);
    6. any other line drops pending tags, since tags only belong to the keyword right after them.
    """
    scenarios: list[Scenario] = []
    pending: list[str] = []
    feature: list[str] = []
    rule: list[str] = []
    fence: str | None = None
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if fence is not None:
            # Inside a doc string: only its closing fence matters.
            if line.startswith(fence):
                fence = None
            continue
        if line.startswith(('"""', "```")):
            fence = line[:3]
            continue
        if not line or line.startswith("#"):
            continue
        if line.startswith("@"):
            pending += [word for word in line.split("#", 1)[0].split() if word.startswith("@")]
            continue
        if line.startswith("Feature:"):
            feature, rule, pending = pending, [], []
        elif line.startswith("Rule:"):
            rule, pending = pending, []
        elif line.startswith(SCENARIO_KEYWORDS):
            keyword = next(k for k in SCENARIO_KEYWORDS if line.startswith(k))
            specs = _spec_numbers([*feature, *rule, *pending])
            name = line[len(keyword) :].strip()
            scenarios.append(Scenario(path, number, name, specs, tuple(pending)))
            pending = []
        elif line.startswith(EXAMPLES_KEYWORDS) and scenarios:
            last = scenarios[-1]
            scenarios[-1] = Scenario(
                last.path,
                last.line,
                last.name,
                last.specs | _spec_numbers(pending),
                last.tags + tuple(pending),
            )
            pending = []
        else:
            # Background, a step or description text: tags never carry past it.
            pending = []
    return scenarios


def _spec_numbers(tags: list[str]) -> frozenset[int]:
    """The spec numbers named by @spec-NNN tags, as numbers, so @spec-7 and @spec-007 agree."""
    return frozenset(int(m.group(1)) for tag in tags if (m := SPEC_TAG.fullmatch(tag)))


def compare(
    spec: str, criteria: list[Criterion], scenarios: list[Scenario], number: int
) -> CoverageResult:
    """Compare a spec's criteria with its scenarios' criterion tags and say what was found.

    How:
    1. no criteria fails at once (spec 007 AC6), and so does a criterion number used twice;
    2. keep the scenarios that belong to this spec (spec 007 AC8);
    3. count each criterion tag once per scenario; a tag for a number the spec does not have, or
       one that only looks like a criterion tag, is a wrong tag, named with where it is (AC3);
    4. a criterion with no scenario and no exclusion is missing, named with its text (AC2);
    5. nothing missing and nothing wrong passes, with a list of each criterion and its count, or
       its exclusion and reason (AC4, AC9). Every message ends with HONEST (AC11).
    """
    label = f"spec {number:03d} ({spec})"
    if not criteria:
        return _failed(f"Spec {spec} has no criteria (no `- **ACn**` bullets under its heading).")
    twice = sorted(n for n, seen in Counter(c.number for c in criteria).items() if seen > 1)
    if twice:
        names = ", ".join(f"AC{n}" for n in twice)
        return _failed(f"Spec {spec} lists {names} twice; each criterion needs its own number.")
    known = {c.number for c in criteria}
    counts: Counter[int] = Counter()
    wrong: list[str] = []
    for scenario in (s for s in scenarios if number in s.specs):
        tagged: set[int] = set()
        for tag in scenario.tags:
            exact = AC_TAG.fullmatch(tag)
            if exact and int(exact.group(1)) in known:
                tagged.add(int(exact.group(1)))
            elif exact or AC_LIKE.match(tag):
                where = f'{scenario.path}:{scenario.line}, scenario "{scenario.name}"'
                wrong.append(f"- {where}: `{tag}`")
        counts.update(tagged)
    missing = [f"- AC{c.number}: {c.text}" for c in criteria if not c.excluded and not counts[c.number]]
    if missing or wrong:
        parts = [f"AC coverage check failed for {label}."]
        if missing:
            parts += ["Criteria with no tagged scenario:", "\n".join(missing)]
        if wrong:
            parts += ["Tags the spec does not have:", "\n".join(wrong)]
        parts.append(
            f"Only scenarios tagged `@spec-{number:03d}` (on the scenario, its Rule or its "
            "Feature) count, and only `@ACn` tags on the scenario itself or its Examples."
        )
        return _failed("\n\n".join(parts))
    rows = [
        f"| AC{c.number} | excluded: {c.excluded} |" if c.excluded else f"| AC{c.number} | {counts[c.number]} |"
        for c in criteria
    ]
    table = "\n".join(["| Criterion | Scenarios |", "|---|---|", *rows])
    heading = f"AC coverage for {label}: every criterion has a tagged scenario."
    return CoverageResult(True, f"{heading}\n\n{table}\n\n{HONEST}")


def _failed(text: str) -> CoverageResult:
    """A failed result whose message ends with the AC11 sentence."""
    return CoverageResult(False, f"{text}\n\n{HONEST}")


def check_spec(repo: Path, project: Project, spec: str) -> CoverageResult:
    """Compare one spec (a path relative to repo) with the project's scenarios.

    How: read the spec (a missing file fails, naming it, spec 007 AC6), take its number from the
    file name, read every scenario of the project (project_scenarios) and compare.
    """
    path = repo / spec
    found = SPEC_FILE.match(spec)
    if found is None or not path.is_file():
        return _failed(f"The check looked for spec {spec} and could not find it.")
    criteria = read_criteria(path.read_text(encoding="utf-8"))
    return compare(spec, criteria, project_scenarios(repo, project), int(found.group(1)))


def project_scenarios(repo: Path, project: Project) -> list[Scenario]:
    """Every scenario in the `.feature` files git tracks under the project's test paths.

    Why tracked files only: a file never committed is not on the PR. How: `git ls-files -z` lists
    the tracked paths, unquoted and NUL-separated; those under `[paths] tests` ending in .feature
    are read from the working tree, in path order.
    """
    listed = _git(repo, "ls-files", "-z").split("\0")
    paths = sorted(p for p in listed if p.endswith(".feature") and matches(p, project.tests))
    scenarios: list[Scenario] = []
    for path in paths:
        file = repo / path
        if file.is_file():
            scenarios += read_scenarios(file.read_text(encoding="utf-8"), path)
    return scenarios


def spec_of_pr(repo: Path, *, base: str, head: str) -> tuple[str | None, str]:
    """The spec file the PR delivers, or None with the reason (spec 007 AC6, plan 007).

    How: `git diff --name-status base...head` lists the files the PR adds (A) and changes (M)
    since it left base; of those that are spec files (SPEC_FILE), exactly one added one wins,
    else exactly one changed one; none, or more than one at the same level, is the reason.
    """
    out = _git(repo, "diff", "--name-status", "--no-renames", "-z", f"{base}...{head}")
    fields = out.split("\0")[:-1]
    pairs = list(zip(fields[::2], fields[1::2], strict=True))
    added = sorted(p for s, p in pairs if s.startswith("A") and SPEC_FILE.match(p))
    changed = sorted(p for s, p in pairs if s.startswith("M") and SPEC_FILE.match(p))
    for group in (added, changed):
        if len(group) == 1:
            return group[0], ""
        if len(group) > 1:
            return None, "The PR delivers more than one spec: " + ", ".join(group) + "."
    return None, (
        f"The check looked for a spec file the PR adds or changes under `{SPECS}` and found "
        "no spec."
    )


def check_pr_files(repo: Path, project: Project, *, base: str, head: str) -> CoverageResult:
    """Find the spec the PR delivers (base to head) and check it; no spec fails (AC6)."""
    spec, reason = spec_of_pr(repo, base=base, head=head)
    if spec is None:
        return _failed(reason)
    return check_spec(repo, project, spec)


def check_pr(
    repo: Path, project: Project, github: GitHub, *, pr: int, base: str, trusted: frozenset[str]
) -> CoverageResult:
    """The CI check for one PR, on every push (spec 007 AC5).

    Why it can wait: a spec under review has no scenarios yet, and failing it would only add
    noise. So the PR is checked once its tests step has run: a `Scenarios:` commit on the PR, or
    a tests run record posted by a trusted account (harness-step). An agent can name its commits
    freely, but not post a trusted run record, so a PR whose tests step ran is always checked.
    """
    head = github.pull_request(pr).head_sha
    subjects = _git(repo, "log", "--no-merges", "--format=%s", f"{base}..{head}").splitlines()
    records = read_run_records(github.comments(pr), project=project.id, trusted=trusted)
    ran = any(s.startswith("Scenarios:") for s in subjects) or any(
        r.fields.get("step") == "tests" for r in records
    )
    if not ran:
        return CoverageResult(True, "AC coverage not checked yet: the tests step has not run.")
    return check_pr_files(repo, project, base=base, head=head)


def _git(repo: Path, *args: str) -> str:
    """Run one read-only git command in repo and return its output; a failure raises."""
    return subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        ["git", "-C", str(repo), *args],  # noqa: S607 (git from PATH, as everywhere in vidhi)
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def main() -> None:
    """Console entry point `harness-ac-coverage`. Exit 0 passed, 1 failed, 2 settings or GitHub.

    With --pr (CI) it checks the PR from --base; with --spec (by hand) it checks one spec against
    the working tree. The message is printed, and in Actions also written to the job summary.
    """
    # Imported here: step pulls in the Claude runner, which the by-hand mode does not need.
    from vidhi.step import client_for, trusted_accounts

    parser = argparse.ArgumentParser(description="Every criterion has a tagged scenario.")
    parser.add_argument("--pr", type=int, help="check this PR (CI); needs --base")
    parser.add_argument("--base", help="with --pr: the PR's base commit")
    parser.add_argument("--spec", help="without --pr: the spec file to check")
    args = parser.parse_args()
    root = Path.cwd()
    try:
        project = load_project(root)
        if args.pr is not None:
            if not args.base:
                parser.error("--pr needs --base")
            github = client_for(project)
            trusted = trusted_accounts(project)
            result = check_pr(root, project, github, pr=args.pr, base=args.base, trusted=trusted)
        elif args.spec:
            result = check_spec(root, project, args.spec)
        else:
            parser.error("give --pr and --base, or --spec")
    except (ProjectConfigError, GitHubError, ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    print(result.message)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(result.message + "\n")
    sys.exit(0 if result.passed else 1)
