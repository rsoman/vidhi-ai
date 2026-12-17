"""How the product owner writes criteria and splits requirements (specs 018 and 019).

These rules are instructions to the product owner, carried by the plugin's `issue` and `spec`
skills, the product-owner role rule, the writing rule and the spec templates. A model follows
them; no code runs them. So these tests pin what can be checked mechanically: that each
instruction is written where the product owner (or the reviewer) reads it, in words a reader can
find. Whether a live run follows them is the owner's check on the first real spec.

Each test reads the real repository files, because the files themselves are what the criteria are
about.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ISSUE_SKILL = ROOT / "skills" / "issue" / "SKILL.md"
SPEC_SKILL = ROOT / "skills" / "spec" / "SKILL.md"
ROLE_RULE = ROOT / "rules" / "roles" / "product-owner.md"
WRITING_RULE = ROOT / "rules" / "core" / "writing.md"
TEMPLATES = (ROOT / "specs" / "_template.md", ROOT / "templates" / "spec.md")


def _text(path: Path) -> str:
    """A file's text with runs of whitespace (line wraps included) folded to one space.

    The files wrap at 100 columns, so a phrase can break across lines; folding lets a test look for
    the phrase without caring where the wrap falls.
    """
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8"))


def _has(path: Path, *patterns: str) -> None:
    """Assert that every regex in `patterns` matches the folded text of `path`, ignoring case.

    The failure message names the file and the missing pattern, so a red test says which
    instruction is absent.
    """
    text = _text(path)
    for pattern in patterns:
        assert re.search(pattern, text, re.IGNORECASE), f"{path.name} lacks: {pattern}"


# Spec 018: criteria that can only be read one way.


@pytest.mark.spec018_AC1
def test_each_criterion_states_one_behaviour_who_acts_what_they_do_and_observe() -> None:
    for path in (ROLE_RULE, SPEC_SKILL):
        _has(path, r"one behaviour", r"who acts, what they do and what they observe")


@pytest.mark.spec018_AC2
def test_vague_words_need_a_number_or_exact_text() -> None:
    for path in (ROLE_RULE, SPEC_SKILL):
        _has(path, r"fast, clear, easy or properly", r"only with a number or the exact text")


@pytest.mark.spec018_AC3
def test_a_criterion_that_cannot_be_a_scenario_is_marked_with_its_reason() -> None:
    for path in (ROLE_RULE, SPEC_SKILL):
        _has(path, r"Not testable by a scenario: <reason>")


@pytest.mark.spec018_AC4
def test_failures_are_caught_before_any_change_or_slow_work() -> None:
    for path in (ROLE_RULE, SPEC_SKILL):
        _has(
            path, r"each input, setting or access", r"before any change .{0,40}slow or costly work"
        )


@pytest.mark.spec018_AC5
def test_the_message_names_what_failed_and_what_to_do() -> None:
    for path in (ROLE_RULE, SPEC_SKILL):
        _has(path, r"message names what failed and what to do")


@pytest.mark.spec018_AC6
def test_several_problems_found_together_are_reported_together() -> None:
    for path in (ROLE_RULE, SPEC_SKILL):
        _has(path, r"several problems .{0,30}reported together")


@pytest.mark.spec018_AC7
def test_a_word_with_a_meaning_the_glossary_forbids_is_blocking() -> None:
    _has(WRITING_RULE, r"\*\*B\*\* .{0,200}glossary", r"never has is a blocking finding")


@pytest.mark.spec018_AC8
def test_a_new_term_is_defined_and_added_to_the_glossary_in_the_same_pr() -> None:
    for path in (ROLE_RULE, SPEC_SKILL):
        _has(path, r"new term", r"added to the glossary in the same PR")


@pytest.mark.spec018_AC9
def test_a_project_without_a_glossary_starts_one() -> None:
    for path in (ROLE_RULE, SPEC_SKILL):
        _has(path, r"no glossary yet", r"Words used")


@pytest.mark.spec018_AC10
def test_both_templates_state_the_plan_review_defaulting_to_needed() -> None:
    for path in TEMPLATES:
        _has(
            path, r"\*\*Plan review:\*\* needed \| not needed", r"left out, a plan review is needed"
        )


# Spec 019: one requirement at a time.


@pytest.mark.spec019_AC1
def test_separate_requirements_are_named_before_the_first_question() -> None:
    _has(
        ISSUE_SKILL,
        r"more than one separate requirement",
        r"name each one before your first question",
    )


@pytest.mark.spec019_AC2
def test_one_issue_is_proposed_for_each_with_order_and_dependencies() -> None:
    _has(ISSUE_SKILL, r"one issue for each", r"in order and with its dependencies")


@pytest.mark.spec019_AC3
def test_separate_means_it_could_ship_alone_and_coupled_parts_stay_together() -> None:
    _has(
        ISSUE_SKILL,
        r"could ship alone and still be useful",
        r"only make sense together .{0,60}one issue",
        r"say why",
    )


@pytest.mark.spec019_AC4
def test_the_owner_can_merge_split_or_drop_the_proposed_issues() -> None:
    _has(ISSUE_SKILL, r"merge, split or drop")


@pytest.mark.spec019_AC5
def test_no_issue_is_created_before_the_owners_yes() -> None:
    _has(ISSUE_SKILL, r"no issue is created before the owner's yes")


@pytest.mark.spec019_AC6
def test_a_large_issue_gets_a_split_proposal_at_the_spec_step() -> None:
    _has(SPEC_SKILL, r"more than 12 criteria", r"more than one capability page", r"propose a split")


@pytest.mark.spec019_AC7
def test_an_issue_with_several_goals_gets_a_split_proposal_at_the_spec_step() -> None:
    _has(SPEC_SKILL, r"more than one independent goal")


@pytest.mark.spec019_AC8
def test_an_issue_kept_whole_says_so_and_why_in_the_spec() -> None:
    _has(SPEC_SKILL, r"keeps it whole, the spec says so and why")
