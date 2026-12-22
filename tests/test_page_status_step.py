"""The product owner marks a fixed page criterion built, after QA (spec 041 AC10, plan 041).

A bug PR tied to a page criterion gets one product-owner step once review and QA are clean on the
current commit. The step's own commit changes only a product page, so review and QA are not run
again for it, but any later code change brings them back.
"""

import re
from dataclasses import replace
from pathlib import Path

import pytest

from tests.test_pipeline_moves import HEAD, run
from vidhi.core.markers import Marker
from vidhi.core.pipeline import PrState, next_move
from vidhi.core.steps import STEP_ROLES

ROOT = Path(__file__).resolve().parents[1]

FROZEN = [run("bug-check", "h0", freeze="h0")]
CHECKED = [*FROZEN, run("implement", "h1"), run("review"), run("qa")]
BUG = PrState(spec_approved=False, bug=True, head=HEAD, records=CHECKED)


def _after(*extra: Marker) -> PrState:
    """The bug PR with more run records after the checked ones."""
    return replace(BUG, records=[*CHECKED, *extra])


@pytest.mark.spec041_AC10
def test_the_step_belongs_to_the_product_owner() -> None:
    assert STEP_ROLES["page-status"] == "product-owner"


@pytest.mark.spec041_AC10
def test_a_clean_bug_pr_gets_the_page_status_step_before_the_walkthrough() -> None:
    assert next_move(BUG).step == "page-status"


@pytest.mark.spec041_AC10
def test_a_feature_pr_never_gets_it() -> None:
    feature = replace(BUG, bug=False, spec_approved=True)
    assert next_move(feature).step == "walkthrough"


@pytest.mark.spec041_AC10
def test_after_the_step_ran_the_pr_goes_on_without_review_and_qa_again() -> None:
    # The step's commit moved the head, so review and QA ran on an earlier commit.
    moved = replace(_after(run("page-status")), head="h3")
    assert next_move(moved).step == "walkthrough"


@pytest.mark.spec041_AC10
def test_a_later_code_change_brings_review_back() -> None:
    changed = replace(_after(run("page-status"), run("fix", "h2")), head="h4")
    assert next_move(changed).step == "review"


@pytest.mark.spec041_AC10
def test_a_failed_page_status_run_is_tried_again() -> None:
    assert next_move(_after(run("page-status", outcome="failed"))).step == "page-status"


@pytest.mark.spec041_AC10
def test_the_skill_flips_only_the_row_and_adds_no_commit_when_nothing_applies() -> None:
    text = re.sub(r"\s+", " ", (ROOT / "skills" / "page-status" / "SKILL.md").read_text("utf-8"))
    assert "not yet working" in text and "`built`" in text
    assert re.search(r"no page criterion.{0,120}(no commit|change nothing)", text, re.IGNORECASE)
    assert "only the status" in text
