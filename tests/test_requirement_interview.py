"""The requirement interview and the cross-spec check (spec 005 AC1 to AC17, plan 005).

Both are instructions to the product owner, carried by the plugin's `issue` and `spec` skills,
the product-owner role rule and agent, and the project template's issue forms. A model follows
them; no code runs them. So these tests pin what can be checked mechanically: that each AC's
instruction is written where the product owner reads it, in words a reviewer can find, and that
the issue forms have a place for what the interview produces. Whether a live interview follows
them is the owner's check on the first real run (plan 005, "Checks").

Each test reads the real repository files, as `test_team_files.py` does, because the files
themselves are what the ACs are about.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ISSUE_SKILL = ROOT / "skills" / "issue" / "SKILL.md"
SPEC_SKILL = ROOT / "skills" / "spec" / "SKILL.md"
ROLE_RULE = ROOT / "rules" / "roles" / "product-owner.md"
AGENT = ROOT / "agents" / "product-owner.md"
FORMS = ROOT / "project-template" / ".github" / "ISSUE_TEMPLATE"
PRODUCT_PAGE = ROOT / "docs" / "product" / "intake-and-spec.md"
SPEC_005 = ROOT / "specs" / "005-requirement-interview-and-cross-spec-check.md"


def _text(path: Path) -> str:
    """A file's text with runs of whitespace (line wraps included) folded to one space.

    The skills wrap at 100 columns, so a phrase can break across lines; folding lets a test look
    for the phrase without caring where the wrap falls.
    """
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8"))


def _has(path: Path, *patterns: str) -> None:
    """Assert that every regex in `patterns` matches the folded text of `path`, ignoring case.

    The failure message names the file and the first missing pattern, so a red test says which
    instruction is absent.
    """
    text = _text(path)
    for pattern in patterns:
        assert re.search(pattern, text, re.IGNORECASE), (
            f"{path.relative_to(ROOT)}: no match for {pattern!r}"
        )


def _form_ids(form: str) -> set[str]:
    """The `id:` of every field in one issue form, read as text (no YAML library, rule 4)."""
    text = (FORMS / form).read_text(encoding="utf-8")
    return set(re.findall(r"(?m)^    id: (\S+)$", text))


# The interview, when an issue is raised (AC1 to AC8).


@pytest.mark.spec005_AC1
def test_the_issue_step_reads_the_project_and_says_what_it_knows_before_asking() -> None:
    """AC1: before the first question it reads specs, product pages, decision records and open
    issues, names duplicates, says what it knows and how many open decisions it sees."""
    _has(
        ISSUE_SKILL,
        r"before (the|your) first question",
        r"specs/",
        r"docs/product/",
        r"docs/adr/",
        r"design records?",
        r"open issues",
        r"duplicates",
        r"what you already know",
        r"how many open decisions",
    )


@pytest.mark.spec005_AC2
def test_the_interview_asks_one_question_at_a_time_with_a_recommendation() -> None:
    """AC2: one question at a time, each with a recommended answer and a one-line reason, never
    one that the line, an earlier answer or the documents already answer."""
    _has(
        ISSUE_SKILL,
        r"one question at a time",
        r"recommended answer",
        r"one-line reason",
        r"never ask what the owner's line, an earlier answer or the project's documents already "
        r"answer",
    )
    _has(ROLE_RULE, r"one question at a time")


@pytest.mark.spec005_AC3
def test_a_question_waits_until_everything_it_depends_on_is_answered() -> None:
    """AC3: a question is asked only once every decision it depends on is answered."""
    _has(ISSUE_SKILL, r"only when everything it depends on is (already )?answered")


@pytest.mark.spec005_AC4
def test_the_interview_covers_every_branch_of_the_requirement() -> None:
    """AC4: who and why, what they do and see, what must not happen, failures and edge cases,
    out of scope, and how the owner will know it works, as far as each applies."""
    _has(
        ISSUE_SKILL,
        r"who .{0,20}for and why",
        r"what they do and see",
        r"what must not happen",
        r"failures and edge cases",
        r"out of scope",
        r"how the owner will know it works",
        r"as far as each applies",
    )


@pytest.mark.spec005_AC5
def test_the_interview_ends_when_nothing_is_open_or_the_owner_says_enough() -> None:
    """AC5: it ends when nothing is open or the owner says that is enough; what is still open
    and every assumption go into the issue, which has a field for them."""
    _has(
        ISSUE_SKILL,
        r"no decision is left open",
        r"that is enough",
        r"every decision still open and every assumption",
    )
    for form in ("feature.yml", "bug.yml"):
        assert "open_decisions" in _form_ids(form), f"{form}: no open_decisions field"


@pytest.mark.spec005_AC6
def test_a_question_that_needs_something_to_look_at_goes_to_the_design_step() -> None:
    """AC6: a question that needs something to look at is not asked in words; it is recorded as
    a decision for the design step."""
    _has(
        ISSUE_SKILL,
        r"needs something to look at",
        r"not (asked|ask it) in words",
        r"decision for the design step",
    )


@pytest.mark.spec005_AC7
def test_the_understanding_is_shown_and_kept_in_the_issue_before_anything_is_created() -> None:
    """AC7: before the draft it shows each decision with the owner's answer, the issue keeps
    that list, and nothing is created until the owner accepts the shown draft."""
    _has(
        ISSUE_SKILL,
        r"each decision with the owner's answer",
        r"before the draft",
        r"only after the owner says yes",
    )
    for form in ("feature.yml", "bug.yml"):
        assert "decisions" in _form_ids(form), f"{form}: no decisions field"


@pytest.mark.spec005_AC8
def test_the_deep_interview_is_the_default_and_short_is_on_request() -> None:
    """AC8: deep by default; the owner asks for the short Q&A when starting and gets a few
    questions at a time, as in v0.1.0."""
    _has(
        ISSUE_SKILL,
        r"the deep interview is the default",
        r"--short",
        r"a few questions at a time",
    )
    # The skill's one-line description, which the owner sees in the command list, says both.
    description = re.search(r"(?m)^description: (.+)$", ISSUE_SKILL.read_text(encoding="utf-8"))
    assert description is not None
    assert re.search(r"interview", description.group(1), re.IGNORECASE)
    assert "--short" in description.group(1)


# The cross-spec check, when an issue becomes a spec (AC9 to AC16).


@pytest.mark.spec005_AC9
def test_the_spec_step_compares_the_requirement_with_every_spec_and_product_page() -> None:
    """AC9: every existing spec and product page is compared, and each overlap and contradiction
    is named with the spec and AC it concerns."""
    _has(
        SPEC_SKILL,
        r"every (existing )?spec in `specs/` and every product page in `docs/product/`",
        r"overlap",
        r"contradiction",
        r"with the spec and AC",
    )
    _has(ROLE_RULE, r"every spec and product page")


@pytest.mark.spec005_AC10
def test_a_contradiction_stops_the_spec_and_an_overlap_is_pointed_to() -> None:
    """AC10: a contradiction with an approved AC stops the spec until the owner answers; an
    overlap is pointed to, not restated."""
    _has(
        SPEC_SKILL,
        r"contradiction with an approved AC stops the spec",
        r"never change or override an approved AC without the owner's answer",
        r"point to the existing AC",
        r"do not restate",
    )


@pytest.mark.spec005_AC11
def test_blind_spots_are_listed_as_questions_with_a_recommendation() -> None:
    """AC11, as since changed: blind spots are looked for from six angles and asked with
    a recommended answer."""
    _has(
        SPEC_SKILL,
        r"blind spots",
        r"six angles",
        r"who",
        r"input",
        r"state",
        r"surroundings",
        r"dependencies",
        r"consequences",
        r"question with a recommended answer",
    )


@pytest.mark.spec005_AC12
def test_at_most_three_enhancements_are_offered_and_none_is_taken_without_a_yes() -> None:
    """AC12: at most three optional enhancements, each with a recommendation and its cost; one
    becomes an AC only on the owner's yes, otherwise it is listed as offered and not taken."""
    _has(
        SPEC_SKILL,
        r"at most three enhancements",
        r"cost to the owner",
        r"only when the owner (says|said) yes",
        r"offered and not taken",
    )


@pytest.mark.spec005_AC13
def test_all_questions_go_out_in_one_round_with_the_gaps() -> None:
    """AC13: contradictions, blind spots, enhancements and the spec 002 AC4 gaps go out in one
    round; a second round only when answers open new gaps."""
    _has(
        SPEC_SKILL,
        r"one round of numbered questions",
        r"contradictions, blind spots(,)? and enhancements",
        r"second (round )?only (if|when) the answers open new gaps",
    )


@pytest.mark.spec005_AC14
def test_every_spec_pr_shows_what_was_compared_and_found() -> None:
    """AC14: the spec PR names what was compared and what was found, and says when nothing was."""
    _has(
        SPEC_SKILL,
        r"## Cross-spec check",
        r"compared",
        r"overlaps, contradictions, blind spots and enhancements",
        r"Nothing found",
    )


@pytest.mark.spec005_AC15
def test_a_changed_approved_ac_is_named_and_its_old_wording_kept() -> None:
    """AC15: a spec that changes an approved AC names the AC it replaces, and the product page
    keeps the old wording in its history."""
    _has(
        SPEC_SKILL,
        r"names? the AC it replaces",
        r"History",
        r"old wording",
    )


@pytest.mark.spec005_AC16
def test_a_project_with_no_specs_still_gets_the_check() -> None:
    """AC16: with no specs yet, the check still runs and the spec PR says there was nothing to
    compare."""
    _has(SPEC_SKILL, r"no specs yet", r"nothing to compare")


# What spec 005 changes in spec 002 (AC17).


@pytest.mark.spec005_AC17
def test_spec_005_replaces_the_short_q_and_a_and_adds_to_the_spec_step() -> None:
    """AC17: the issue step follows spec 005 (the short Q&A is only on request); the spec step
    keeps spec 002 AC3 to AC5 and adds spec 005 AC9 to AC16; the product page records the
    replacement as approved and the new criteria as built."""
    _has(ISSUE_SKILL, r"spec 005 AC1 to AC8")
    _has(SPEC_SKILL, r"spec 002 AC3 to AC5", r"spec 005 AC9 to AC16")
    _has(AGENT, r"interview", r"cross-spec check")
    text = PRODUCT_PAGE.read_text(encoding="utf-8")
    # SPEC-16, the old list of blind spots, was since replaced and is kept in the history.
    assert re.search(r"(?m)^\| SPEC-16 \|.*\| SPEC-67 \|", text)
    for number in [*range(6, 16), *range(17, 22)]:
        row = re.search(rf"(?m)^\| SPEC-{number} \|.*\| (\w+) \|$", text)
        assert row is not None, f"SPEC-{number} missing"
        assert row.group(1) == "built", f"SPEC-{number} is {row.group(1)}"
    assert "pending the owner's approval" not in text
    _has(SPEC_005, r"\*\*Status:\*\* approved")
