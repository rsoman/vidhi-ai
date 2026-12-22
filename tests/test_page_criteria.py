"""A bug can be tied to a product page criterion (spec 041, plan 041).

The rules are read from product page tables on plain text, then from a real git repository (only
the base branch counts), and the words of the skills that use them are checked. A live bug run
follows the skills; that is the owner's manual check.
"""

import re
from pathlib import Path

import pytest

from tests.conftest import git
from tests.fakes import FakeGitHub
from tests.test_ac_coverage import _commit, _write
from vidhi.cli import page_criteria as cli
from vidhi.core.context import PrContext
from vidhi.core.page_criteria import (
    counts_for_bug,
    find_criterion,
    next_id,
    read_page_criteria,
    spec_acs,
)
from vidhi.core.project import load_project
from vidhi.services import ac_coverage
from vidhi.services.page_criteria import pages_at

ROOT = Path(__file__).resolve().parents[1]

PAGE = """# Lessons

## Current criteria

| Id | Criterion | Source | Status |
|---|---|---|---|
| LES-1 | A learner can save a lesson. | existing behaviour | built |
| LES-2 | A saved lesson can be deleted. | existing behaviour | not yet working (bug #12) |
| LES-3 | A lesson can be shared. | existing behaviour | not yet working |
| LES-4 | Lessons sync to a phone. | [spec 004 AC3](../../specs/004-sync.md) | planned |
| LES-5 | A lesson has a title. | [spec 004 AC1 to AC2](../../specs/004-sync.md) | built |
"""


def _criteria() -> list:
    """The criteria of the sample page."""
    return read_page_criteria(PAGE, "docs/product/lessons.md")


@pytest.mark.spec041_AC1
def test_a_new_page_criterion_gets_an_id_no_page_uses() -> None:
    assert next_id("LES", _criteria()) == "LES-6"
    assert next_id("NEW", _criteria()) == "NEW-1"


@pytest.mark.spec041_AC1
def test_a_row_marked_existing_behaviour_is_known_as_such() -> None:
    found = {c.id: c.existing for c in _criteria()}
    assert found["LES-1"] and not found["LES-4"]


@pytest.mark.spec041_AC2
def test_a_built_criterion_counts_for_a_bug_and_names_its_id() -> None:
    found = find_criterion(_criteria(), "LES-1")
    assert found is not None and counts_for_bug(found)


@pytest.mark.spec041_AC3
def test_a_criterion_from_a_spec_ac_names_both() -> None:
    found = find_criterion(_criteria(), "LES-5")
    assert found is not None
    assert spec_acs(found.source) == ["spec 004 AC1", "spec 004 AC2"]


@pytest.mark.spec041_AC4
def test_an_id_no_page_has_is_not_found() -> None:
    assert find_criterion(_criteria(), "LES-99") is None


@pytest.mark.spec041_AC6
def test_not_yet_working_counts_only_with_a_linked_bug_issue() -> None:
    linked = find_criterion(_criteria(), "LES-2")
    unlinked = find_criterion(_criteria(), "LES-3")
    assert linked is not None and counts_for_bug(linked)
    assert unlinked is not None and not counts_for_bug(unlinked)


@pytest.mark.spec041_AC7
def test_a_planned_criterion_does_not_count() -> None:
    found = find_criterion(_criteria(), "LES-4")
    assert found is not None and not counts_for_bug(found)


# Reading a real repository: only the base branch counts.


def _repo_with_page(git_repo: Path) -> str:
    """A repository whose main branch holds the sample page; returns main's commit."""
    _write(git_repo, "docs/product/lessons.md", PAGE)
    return _commit(git_repo, "pages")


@pytest.mark.spec041_AC5
def test_a_criterion_added_by_the_bugs_own_branch_does_not_count(git_repo: Path) -> None:
    base = _repo_with_page(git_repo)
    git(git_repo, "checkout", "-q", "-b", "bug-9")
    _write(git_repo, "docs/product/lessons.md", PAGE + "| LES-9 | Added. | x | built |\n")
    _commit(git_repo, "Red: bug #9")
    ids = {c.id for page in pages_at(git_repo, base) for c in read_page_criteria(page[1], page[0])}
    assert "LES-1" in ids
    assert "LES-9" not in ids


@pytest.mark.spec041_AC2
@pytest.mark.spec041_AC4
@pytest.mark.spec041_AC7
def test_the_command_says_whether_a_criterion_counts(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _repo_with_page(git_repo)
    monkeypatch.chdir(git_repo)
    results: dict[str, tuple[int, str]] = {}
    for criterion in ("LES-1", "LES-4", "LES-99"):
        monkeypatch.setattr(
            "sys.argv", ["harness-page-criteria", "find", criterion, "--base", base]
        )
        with pytest.raises(SystemExit) as stop:
            cli.main()
        results[criterion] = (int(stop.value.code or 0), capsys.readouterr().out)
    assert results["LES-1"][0] == 0 and "LES-1" in results["LES-1"][1]
    assert results["LES-4"][0] == 1 and "not built yet" in results["LES-4"][1]
    assert results["LES-99"][0] == 1 and "neither" in results["LES-99"][1]


@pytest.mark.spec041_AC1
def test_the_command_prints_the_next_free_id(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _repo_with_page(git_repo)
    monkeypatch.chdir(git_repo)
    monkeypatch.setattr("sys.argv", ["harness-page-criteria", "next-id", "LES", "--base", base])
    with pytest.raises(SystemExit) as stop:
        cli.main()
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == "LES-6"


# A bug PR has no spec: the coverage check is not failed for it.


@pytest.mark.spec041_AC8
def test_a_bug_pr_with_no_spec_is_not_failed_by_the_coverage_check(git_repo: Path) -> None:
    base = _repo_with_page(git_repo)
    _write(git_repo, "backend/tests/test_save.py", "def test_it():\n    assert False\n")
    _commit(git_repo, "Red: bug #12")
    github = FakeGitHub()
    github.head_sha = git(git_repo, "rev-parse", "HEAD")
    context = PrContext(load_project(git_repo), github, frozenset(), frozenset())
    result = ac_coverage.check_pr(git_repo, context, pr=7, base=base)
    assert result.passed
    assert "not checked yet" in result.message


# The skills.


def _folded(*parts: str) -> str:
    """A skill's text with whitespace folded to one space."""
    return re.sub(r"\s+", " ", ROOT.joinpath(*parts).read_text(encoding="utf-8"))


@pytest.mark.spec041_AC2
@pytest.mark.spec041_AC3
@pytest.mark.spec041_AC4
@pytest.mark.spec041_AC5
@pytest.mark.spec041_AC6
@pytest.mark.spec041_AC7
def test_the_bug_skill_ties_a_bug_to_a_spec_ac_or_a_page_criterion() -> None:
    text = _folded("skills", "bug", "SKILL.md")
    assert "harness-page-criteria find" in text
    assert "page criterion" in text
    assert re.search(r"names? both", text)
    assert "neither" in text and "ai:needs-spec" in text
    assert "not built yet" in text


@pytest.mark.spec041_AC9
def test_the_reviews_judge_a_page_criterion_pr_against_it() -> None:
    for skill in ("bug-repro", "bug-check", "review", "qa"):
        text = _folded("skills", skill, "SKILL.md")
        assert "page criterion" in text, skill


@pytest.mark.spec041_AC10
@pytest.mark.spec041_AC11
def test_the_fix_updates_the_page_and_a_later_spec_names_the_criterion() -> None:
    text = _folded("skills", "bug-repro", "SKILL.md") + _folded("skills", "implement", "SKILL.md")
    assert "built" in text
    assert "keeps the old wording" in _folded("skills", "spec", "SKILL.md")


@pytest.mark.spec041_AC1
def test_the_onboard_skill_writes_page_criteria_marked_existing_behaviour() -> None:
    text = _folded("skills", "onboard", "SKILL.md")
    assert "harness-page-criteria next-id" in text
    assert "existing behaviour" in text
