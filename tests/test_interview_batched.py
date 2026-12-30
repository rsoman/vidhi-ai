"""The interview on GitHub asks its questions together (spec 073, plan 073).

The interview is instructions to the product owner, carried by the issue skill, the role rule and
the agent. A model follows them; no code runs them. So these tests read the real files and check
that each criterion's instruction is written where the product owner reads it. Whether a live
interview obeys them is the owner's check on a real interview on GitHub (plan 073, "Tests").
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ISSUE_SKILL = ROOT / "skills" / "issue" / "SKILL.md"
ROLE_RULE = ROOT / "rules" / "roles" / "product-owner.md"
AGENT = ROOT / "agents" / "product-owner.md"
SETUP_GUIDE = ROOT / "docs" / "setup-guide.md"
SYSTEM_DESIGN = ROOT / "docs" / "system" / "technical-design.md"
PRODUCT_PAGE = ROOT / "docs" / "product" / "intake-and-spec.md"


def _comment_mode() -> str:
    """The text of the issue skill's comment mode, with runs of whitespace folded to one space."""
    text = ISSUE_SKILL.read_text(encoding="utf-8")
    return re.sub(r"\s+", " ", text.split("## Comment mode", 1)[1])


def _has(text: str, *patterns: str) -> None:
    """Assert that every regex matches the text, ignoring case."""
    for pattern in patterns:
        assert re.search(pattern, text, re.IGNORECASE), f"no match for {pattern!r}"


def _file(path: Path) -> str:
    """A file's text with runs of whitespace folded to one space."""
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8"))


@pytest.mark.spec073_AC1
def test_the_first_comment_holds_every_independent_question() -> None:
    """AC1: duplicates, what is known, decisions to settle, and every independent question,
    up to 8, numbered, each with a recommended answer and a one-line reason."""
    _has(
        _comment_mode(),
        r"every question whose answer does not depend on",
        r"up to 8",
        r"numbered from 1",
        r"recommended answer and a one-line reason",
    )


@pytest.mark.spec073_AC2
def test_every_question_comment_ends_with_an_example_answer() -> None:
    """AC2: an example answer line that takes every recommendation."""
    _has(_comment_mode(), r"ends with an example answer line", r"Example: 1 yes, 2 b, 3 yes")


@pytest.mark.spec073_AC3
def test_one_reply_answers_all_the_questions() -> None:
    """AC3: one approver comment of numbered answers answers all; nothing is posted between."""
    _has(
        _comment_mode(),
        r"one comment that gives answers by number is the answer to all the questions it names",
        r"posts nothing between",
    )


@pytest.mark.spec073_AC4
def test_a_missing_or_unclear_answer_is_asked_again_under_its_number() -> None:
    """AC4: no answer or none of the choices: asked again, same number; answered ones are not."""
    _has(
        _comment_mode(),
        r"no answer.{0,60}none of its choices",
        r"again.{0,40}under its own number",
        r"never asks an answered question again",
    )


@pytest.mark.spec073_AC5
def test_an_answer_to_an_unknown_number_is_left_out_and_said() -> None:
    """AC5: a number no question has is left out and the next comment says so in one line."""
    _has(_comment_mode(), r"number that no question .{0,40}has", r"says so in one line")


@pytest.mark.spec073_AC6
def test_dependent_questions_wait_and_opened_ones_come_together() -> None:
    """AC6: a dependent question waits; opened ones come with every other free question,
    numbered on from the last number used."""
    _has(
        _comment_mode(),
        r"depends on a question not yet answered.{0,40}left out",
        r"opened.{0,80}together with every other question",
        r"numbered on from the last number used",
    )


@pytest.mark.spec073_AC7
def test_more_than_eight_questions_go_in_two_comments() -> None:
    """AC7: the first 8 now, the rest in the next comment after the reply."""
    _has(_comment_mode(), r"more than 8.{0,80}first 8.{0,80}rest .{0,40}next comment")


@pytest.mark.spec073_AC8
def test_that_is_enough_ends_it_and_lists_unanswered_questions() -> None:
    """AC8: the draft is shown at once; an unanswered question is listed as open."""
    _has(
        _comment_mode(),
        r"says that is enough, in the reply or in any later comment",
        r"unanswered.{0,80}open decisions and assumptions",
    )


@pytest.mark.spec073_AC9
def test_the_short_form_uses_the_same_numbered_form() -> None:
    """AC9: with the short marker, a few questions in the same numbered form with the example."""
    _has(
        _comment_mode(),
        r"with `--short`, the comment holds a few questions in the same numbered form",
    )


@pytest.mark.spec073_AC10
def test_the_terminal_still_asks_one_question_at_a_time() -> None:
    """AC10: the terminal steps, the rule and the agent keep one question at a time. The skill
    part passes already; it guards against a regression."""
    _has(_file(ISSUE_SKILL), r"Ask one question at a time and wait for the answer")
    _has(_file(ROLE_RULE), r"in the terminal.{0,40}one question at a time")
    _has(_file(AGENT), r"in the terminal.{0,40}one question at a time")
    _has(_file(ROLE_RULE), r"on GitHub.{0,80}together")
    _has(_file(AGENT), r"on GitHub.{0,80}together")


@pytest.mark.spec073_AC11
def test_the_count_counts_every_asking() -> None:
    """AC11: each question is counted every time it is asked."""
    _has(_comment_mode(), r"counted every time it is asked")


@pytest.mark.spec073_AC12
def test_the_docs_say_the_questions_come_together() -> None:
    """AC12: the product page, the setup guide and the system page say it, with the answer form."""
    _has(_file(PRODUCT_PAGE), r"SPEC-66.{0,200}one numbered comment")
    _has(_file(SETUP_GUIDE), r"questions .{0,40}together.{0,200}1 yes, 2 b")
    _has(_file(SYSTEM_DESIGN), r"questions that do not depend on each other.{0,60}one comment")
