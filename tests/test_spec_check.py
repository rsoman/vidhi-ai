"""The spec check: format problems in a spec are found before the owner approves it.

The rules are pure text checks (vidhi.core.spec_check), so most tests feed a spec as a string.
The tests at the end use a real git repository to show which specs a PR's check reads, and read
the workflow, skill and rule files that carry the check to every project.
"""

import re
from pathlib import Path

import pytest

from tests.conftest import git
from vidhi.cli import spec_check as spec_check_cli
from vidhi.core.guard import decide
from vidhi.core.project import load_project
from vidhi.core.spec_check import find_problems, new_problems
from vidhi.services.spec_check import check_pr_specs, check_spec_file

ROOT = Path(__file__).resolve().parents[1]

GOOD = """# 900: Example

- **Status:** draft
- **Plan review:** not needed (text only)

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
  a second line. (issue #1, edge case)

## Decisions

- **Owner decision.** Answered on the issue.
"""


# A new spec also says how each criterion is shown.
PROOF = """
## Proof

| AC | How to cause it | What is seen |
|---|---|---|
| AC1 | Open the page | A list |
| AC2 | Send nothing | An error |
"""


def _kinds(text: str) -> list[str]:
    """The kind of each problem found, in report order."""
    return [problem.kind for problem in find_problems(text)]


def _lines(text: str) -> list[int]:
    """The line of each problem found, in report order."""
    return [problem.line for problem in find_problems(text)]


def test_a_good_spec_has_no_problems() -> None:
    assert find_problems(GOOD) == []


@pytest.mark.parametrize(
    "name", ["017-spec-check", "018-criteria-that-read-one-way", "019-one-requirement-at-a-time"]
)
def test_the_specs_written_with_these_rules_pass(name: str) -> None:
    assert find_problems((ROOT / "specs" / f"{name}.md").read_text("utf-8")) == []


@pytest.mark.spec017_AC3
def test_a_missing_section_is_named() -> None:
    problems = find_problems(GOOD.replace("## Journeys\n", "## Steps\n"))
    assert [p.kind for p in problems] == ["section"]
    assert "Journeys" in problems[0].what
    assert problems[0].line == 1


@pytest.mark.spec017_AC4
def test_a_gap_in_the_numbers_is_reported_at_its_line() -> None:
    text = GOOD.replace("**AC2**", "**AC3**")
    assert _kinds(text) == ["numbering"]
    assert _lines(text) == [
        text.splitlines().index("- **AC3** The owner sees an error that wraps onto") + 1
    ]


@pytest.mark.spec017_AC4
def test_a_repeated_number_and_a_start_other_than_one_are_reported() -> None:
    assert _kinds(GOOD.replace("**AC2**", "**AC1**")) == ["numbering"]
    assert _kinds(GOOD.replace("**AC1**", "**AC0**")) == ["numbering"]


@pytest.mark.spec017_AC5
@pytest.mark.parametrize(
    "bad", ["- AC3 The owner", "- **AC 3** The owner", "**AC3** The owner", "3. **AC3** The owner"]
)
def test_a_criterion_not_in_the_standard_form_is_reported(bad: str) -> None:
    text = GOOD.replace("\n## Decisions", f"{bad} sees more. (issue #1)\n\n## Decisions")
    assert "form" in _kinds(text)


@pytest.mark.spec017_AC5
def test_a_wrapped_line_that_starts_with_an_ac_number_is_not_a_bad_criterion() -> None:
    text = GOOD.replace(
        "  a second line. (issue #1, edge case)", "  a second line. (spec 002\n  AC4)"
    )
    assert find_problems(text) == []


@pytest.mark.spec017_AC6
def test_a_criterion_without_a_source_is_reported() -> None:
    text = GOOD.replace("The owner sees a list. (issue #1)", "The owner sees a list.")
    assert _kinds(text) == ["source"]
    assert "AC1" in find_problems(text)[0].what


@pytest.mark.spec017_AC6
def test_an_excluded_criterion_still_needs_a_source() -> None:
    text = GOOD.replace("(issue #1)\n", "Not testable by a scenario: wording only.\n")
    assert _kinds(text) == ["source"]


@pytest.mark.spec017_AC7
@pytest.mark.parametrize(
    "line",
    ["", "- **Plan review:** needed | not needed (the owner approves this with the ACs)"],
)
def test_a_missing_or_unfilled_plan_review_line_is_reported(line: str) -> None:
    text = GOOD.replace("- **Plan review:** not needed (text only)", line)
    assert _kinds(text) == ["plan review"]


@pytest.mark.spec017_AC7
def test_needed_counts_as_a_plan_review_statement() -> None:
    assert find_problems(GOOD.replace("not needed (text only)", "needed")) == []


@pytest.mark.spec017_AC8
@pytest.mark.parametrize(
    "phrase",
    ["Owner decision needed: which one?", "Open question: when?", "To be decided.", "TBD", "TODO"],
)
def test_an_open_decision_is_reported(phrase: str) -> None:
    text = GOOD.replace("Something.", f"Something. {phrase}")
    assert _kinds(text) == ["open decision"]


@pytest.mark.spec017_AC8
def test_an_answered_decision_and_a_to_do_list_are_not_open() -> None:
    assert find_problems(GOOD.replace("Something.", "The owner keeps a todo list.")) == []


@pytest.mark.spec017_AC9
def test_each_em_dash_is_reported_at_its_line() -> None:
    text = GOOD.replace("Something.", "Some\u2014thing.").replace("Nothing.", "No\u2014thing.")
    assert _kinds(text) == ["em dash", "em dash"]


@pytest.mark.spec017_AC10
def test_all_problems_are_reported_together_in_line_order() -> None:
    text = (
        GOOD.replace("- **Plan review:** not needed (text only)\n", "")
        .replace("## Journeys\n", "## Steps\n")
        .replace("Nothing.", "No\u2014thing.")
        .replace("The owner sees a list. (issue #1)", "The owner sees a list.")
        .replace("**AC2**", "**AC3**")
    )
    kinds = _kinds(text)
    assert sorted(kinds) == sorted(["plan review", "section", "em dash", "source", "numbering"])
    assert _lines(text) == sorted(_lines(text))


@pytest.mark.spec017_AC11
def test_each_problem_says_its_line_and_what_to_change(git_repo: Path) -> None:
    spec = git_repo / "specs" / "900-example.md"
    spec.parent.mkdir()
    spec.write_text(GOOD.replace("Nothing.", "No\u2014thing."), encoding="utf-8")
    result = check_spec_file(git_repo, "specs/900-example.md")
    assert not result.passed
    assert re.search(r"specs/900-example\.md:\d+: .*em dash.*\. .+", result.message)


def _commit(repo: Path, path: str, text: str, message: str) -> str:
    """Write one file, commit it and return the commit id."""
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


OLD = GOOD.replace("- **Plan review:** not needed (text only)\n", "").replace("draft", "approved")


@pytest.mark.spec017_AC12
def test_an_older_spec_the_pr_only_marks_built_passes(git_repo: Path) -> None:
    base = _commit(git_repo, "specs/005-old.md", OLD, "old spec")
    _commit(git_repo, "specs/005-old.md", OLD.replace("approved", "approved (built)"), "built")
    assert check_pr_specs(git_repo, base).passed


@pytest.mark.spec017_AC12
def test_a_new_problem_in_an_older_spec_fails_on_that_line_only(git_repo: Path) -> None:
    base = _commit(git_repo, "specs/005-old.md", OLD, "old spec")
    _commit(git_repo, "specs/005-old.md", OLD.replace("Nothing.", "No\u2014thing."), "dash")
    result = check_pr_specs(git_repo, base)
    assert not result.passed
    assert "em dash" in result.message
    assert "plan review" not in result.message.lower()


@pytest.mark.spec017_AC12
def test_a_spec_the_pr_adds_is_checked_in_full_and_untouched_specs_are_not(git_repo: Path) -> None:
    base = _commit(git_repo, "specs/005-old.md", OLD, "old spec")
    _commit(git_repo, "specs/900-new.md", OLD, "new spec")
    result = check_pr_specs(git_repo, base)
    assert not result.passed
    assert "900-new.md" in result.message
    assert "005-old.md" not in result.message


@pytest.mark.spec017_AC12
def test_a_pr_with_no_spec_passes_and_says_so(git_repo: Path) -> None:
    base = _commit(git_repo, "README.md", "x\n", "readme")
    _commit(git_repo, "specs/_template.md", OLD, "template")
    result = check_pr_specs(git_repo, base)
    assert result.passed
    assert "No spec changed" in result.message


@pytest.mark.spec017_AC12
def test_moved_lines_do_not_make_an_old_problem_new() -> None:
    old = find_problems(OLD)
    moved = find_problems(OLD.replace("Something.", "Something.\n\nMore text."))
    assert new_problems(old, moved) == []


@pytest.mark.spec017_AC2
def test_the_test_guard_runs_the_spec_check_on_every_pr() -> None:
    workflow = (ROOT / ".github" / "workflows" / "test-guard.yml").read_text("utf-8")
    step = workflow[workflow.index("- name: Spec check") :]
    assert "if: ${{ !cancelled() }}" in step.split("- name:")[1]
    assert 'harness-spec-check --base "$BASE_SHA"' in step


@pytest.mark.spec017_AC1
def test_the_product_owner_runs_the_check_before_opening_the_pr() -> None:
    skill = re.sub(r"\s+", " ", (ROOT / "skills" / "spec" / "SKILL.md").read_text("utf-8"))
    rule = re.sub(r"\s+", " ", (ROOT / "rules" / "roles" / "product-owner.md").read_text("utf-8"))
    assert "harness-spec-check --spec" in skill
    assert skill.index("harness-spec-check") < skill.index("open a draft PR")
    assert "open the PR only when it passes" in skill
    assert "harness-spec-check" in rule


def _run_cli(repo: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> int:
    """Run `harness-spec-check` in-process in repo with these arguments and return its exit code."""
    monkeypatch.chdir(repo)
    monkeypatch.setattr("sys.argv", ["harness-spec-check", *args])
    with pytest.raises(SystemExit) as stop:
        spec_check_cli.main()
    return int(stop.value.code or 0)


@pytest.mark.spec017_AC1
def test_the_command_exits_one_on_problems_and_zero_when_clean(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = git_repo / "specs" / "900-example.md"
    spec.parent.mkdir()
    spec.write_text(GOOD + PROOF, encoding="utf-8")
    assert _run_cli(git_repo, monkeypatch, "--spec", "specs/900-example.md") == 0
    spec.write_text(GOOD.replace("Nothing.", "No\u2014thing.") + PROOF, encoding="utf-8")
    assert _run_cli(git_repo, monkeypatch, "--spec", "specs/900-example.md") == 1


@pytest.mark.spec017_AC2
def test_the_command_checks_a_pr_from_its_base(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = _commit(git_repo, "README.md", "x\n", "readme")
    _commit(git_repo, "specs/900-new.md", GOOD + PROOF, "new spec")
    assert _run_cli(git_repo, monkeypatch, "--base", base) == 0


def test_a_missing_file_or_a_bad_base_exits_two(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run_cli(git_repo, monkeypatch, "--spec", "specs/none.md") == 2
    assert "could not read" in capsys.readouterr().err
    assert _run_cli(git_repo, monkeypatch, "--base", "no-such-commit") == 2


@pytest.mark.spec017_AC1
def test_the_guard_lets_the_product_owner_run_the_check(example_repo: Path) -> None:
    project = load_project(example_repo)
    command = 'uvx --from "/plugin" harness-spec-check --spec specs/900-example.md'
    assert decide("product-owner", "Bash", {"command": command}, project).allowed
