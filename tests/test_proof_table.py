"""Each criterion of a spec is proven in a table before QA reads it (spec 047)."""

from pathlib import Path

import pytest

from tests.conftest import git
from vidhi.core.proof_table import proof_problems
from vidhi.services.spec_check import check_pr_specs, check_spec_file

ROOT = Path(__file__).resolve().parent.parent
SPEC = "specs/900-example.md"
OLD = """# 900: Example

- **Plan review:** not needed

## Goal

Something.

## Out of scope

Nothing.

## Journeys

1. A step.

## Assumptions

None.

## Acceptance criteria

- **AC1** The owner sees a list. (issue #1)
- **AC2** The owner sees an error that wraps onto
  a second line. (issue #1)
- **AC3** The guide is short. Not testable by a scenario: a reader judges it. (issue #1)

## Decisions

None.
"""
HEAD_ROWS = "| AC | How to cause it | What is seen |\n|---|---|---|\n"
ROWS = (
    "| AC1 | Open the page | A list |\n"
    '| AC2 | Send `a \\| b` | "Name one thing. Try again with one name." |\n'
    "| AC3 | Read the guide | One page |\n"
)
NEW = f"{OLD}\n## Proof\n\n{HEAD_ROWS}{ROWS}"


def _found(text: str) -> list[str]:
    """What is wrong, one sentence per problem."""
    return [problem.what for problem in proof_problems(text)]


@pytest.mark.spec047_AC1
@pytest.mark.spec047_AC6
def test_a_table_with_a_row_for_each_criterion_passes() -> None:
    assert _found(NEW) == []


@pytest.mark.spec047_AC4
def test_every_kind_of_problem_is_named_with_its_line_and_fix() -> None:
    text = NEW.replace("| AC2 |", "| AC9 |").replace("| One page |", "|  |")
    problems = proof_problems(text)
    lines = text.splitlines()
    assert [problem.what for problem in problems] == [
        "AC2 has no row in the proof table.",
        "The proof table has a row for AC9, which is not in the spec.",
        "The row for AC3 has an empty cell.",
    ]
    assert [lines[problem.line - 1][:9] for problem in problems] == [
        "- **AC2**",
        "| AC9 | S",
        "| AC3 | R",
    ]
    assert all(problem.fix for problem in problems)


@pytest.mark.spec047_AC4
@pytest.mark.parametrize(
    ("row", "problem"),
    [
        ("| AC3 | Read the guide |\n", "The row for AC3 has an empty cell."),
        ("| AC3 |  | One page |\n", "The row for AC3 has an empty cell."),
        ("| AC3 | ... | ... |\n", "The row for AC3 has an empty cell."),
        ("", "AC3 has no row in the proof table."),
    ],
)
def test_a_short_or_missing_row_is_named(row: str, problem: str) -> None:
    assert _found(NEW.replace("| AC3 | Read the guide | One page |\n", row)) == [problem]


@pytest.mark.spec047_AC4
@pytest.mark.parametrize("row", ["| **AC3** | Read | One page |", "|AC3|Read|One page|"])
def test_a_row_may_be_written_a_little_differently(row: str) -> None:
    assert _found(NEW.replace("| AC3 | Read the guide | One page |", row)) == []


@pytest.mark.spec047_AC4
def test_a_spec_without_a_table_names_every_criterion() -> None:
    assert _found(OLD) == [f"AC{n} has no row in the proof table." for n in (1, 2, 3)]


@pytest.mark.spec047_AC4
def test_a_table_in_another_section_does_not_count() -> None:
    assert len(_found(NEW.replace("## Proof", "## Notes"))) == 3
    assert _found(f"{NEW}\n## Notes\n\n| AC7 | x | y |\n") == []


@pytest.mark.spec047_AC4
def test_the_spec_check_lists_them_with_its_other_problems(git_repo: Path) -> None:
    (git_repo / "specs").mkdir()
    text = NEW.replace("## Journeys", "## Steps").replace("| AC1 |", "| AC9 |")
    (git_repo / SPEC).write_text(text, encoding="utf-8")
    result = check_spec_file(git_repo, SPEC)
    assert not result.passed
    assert "Journeys" in result.message
    assert f"{SPEC}:23: AC1 has no row in the proof table." in result.message
    assert "row for AC9" in result.message


def _commit(repo: Path, text: str) -> str:
    """Commit the spec with this text and return the commit."""
    (repo / "specs").mkdir(exist_ok=True)
    (repo / SPEC).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Spec")
    return git(repo, "rev-parse", "HEAD")


@pytest.mark.spec047_AC5
@pytest.mark.parametrize(
    ("before", "after", "passed"),
    [
        (OLD, OLD.replace("Something.", "Something else."), True),
        (OLD, OLD.replace("\n## Decisions", "- **AC4** More. (issue #2)\n\n## Decisions"), True),
        (NEW, NEW.replace("| AC1 | Open the page | A list |\n", ""), False),
        (NEW, OLD, False),
        (NEW, NEW.replace("Something.", "Something else."), True),
    ],
)
def test_only_a_spec_that_had_a_table_must_keep_it(
    git_repo: Path, before: str, after: str, passed: bool
) -> None:
    base = _commit(git_repo, before)
    git(git_repo, "update-ref", "refs/remotes/origin/HEAD", base)
    _commit(git_repo, after)
    assert check_pr_specs(git_repo, base).passed is passed
    assert check_spec_file(git_repo, SPEC).passed is passed


@pytest.mark.spec047_AC5
def test_a_new_spec_needs_a_table(git_repo: Path) -> None:
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-qm", "Settings")
    base = git(git_repo, "rev-parse", "HEAD")
    _commit(git_repo, OLD)
    assert not check_pr_specs(git_repo, base).passed
    assert not check_spec_file(git_repo, SPEC).passed
    _commit(git_repo, NEW)
    assert check_pr_specs(git_repo, base).passed
    assert check_spec_file(git_repo, SPEC).passed


@pytest.mark.spec047_AC1
@pytest.mark.parametrize("number", ["046", "047", "048", "049"])
def test_the_specs_written_with_a_table_pass(number: str) -> None:
    spec = next((ROOT / "specs").glob(f"{number}-*.md"))
    assert _found(spec.read_text(encoding="utf-8")) == []


def _words(*parts: str) -> str:
    """A team file's text on one line, lower case."""
    return " ".join(ROOT.joinpath(*parts).read_text(encoding="utf-8").split()).lower()


@pytest.mark.spec047_AC1
@pytest.mark.parametrize("template", [("templates", "spec.md"), ("specs", "_template.md")])
def test_the_templates_have_the_table(template: tuple[str, str]) -> None:
    text = ROOT.joinpath(*template).read_text(encoding="utf-8")
    assert "\n## Proof\n" in text
    assert HEAD_ROWS.splitlines()[0] in text


@pytest.mark.spec047_AC1
@pytest.mark.spec047_AC2
@pytest.mark.spec047_AC3
@pytest.mark.spec047_AC6
@pytest.mark.spec047_AC7
@pytest.mark.spec047_AC8
@pytest.mark.parametrize(
    ("skill", "rule"),
    [
        ("spec", "one row per criterion"),
        ("spec", "rewrite the criterion"),
        ("spec", "exact text of any message"),
        ("spec", "what the owner does next"),
        ("spec", "how a reader checks it"),
        ("spec", "a term you cannot define"),
        ("spec-answer", "proof table"),
        ("spec-review", "row that would not show its criterion"),
        ("spec-review", "term that is used and not defined"),
        ("tests", "proof table"),
        ("review-tests", "row of the proof table that no scenario covers"),
    ],
)
def test_the_team_is_told_to_use_the_table(skill: str, rule: str) -> None:
    assert rule in _words("skills", skill, "SKILL.md")
