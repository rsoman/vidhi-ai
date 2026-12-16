"""What the designer is told to do with the design system (spec 009 AC5 to AC7).

The designer is an agent, so its behaviour is its instructions. These tests check that the skill,
the rule and the agent file each say the behaviour in plain words, and that the project template
and the setup guide show the `[design]` setting. Whether Claude follows them is the reviewer's and
the owner's check on the design PR.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _text(*parts: str) -> str:
    """A file's text in one line of lower case, so a phrase matches across line breaks."""
    return re.sub(r"\s+", " ", ROOT.joinpath(*parts).read_text("utf-8")).lower()


SKILL = _text("skills", "design", "SKILL.md")
RULE = _text("rules", "roles", "designer.md")
AGENT = _text("agents", "designer.md")


@pytest.mark.spec009_AC5
def test_the_skill_reads_the_design_system_and_the_existing_screens_before_drawing() -> None:
    assert "[design] system" in SKILL
    assert ".harness/project.toml" in SKILL
    assert "existing screens" in SKILL
    assert SKILL.index("[design] system") < SKILL.index("draw the default")


@pytest.mark.spec009_AC5
def test_the_rule_allows_only_what_the_design_system_holds() -> None:
    assert "only tokens, components and patterns the design system holds" in RULE


@pytest.mark.spec009_AC6
def test_an_addition_is_proposed_separately_and_approved_before_any_screen_uses_it() -> None:
    assert "separate comment" in RULE
    assert "before any screen uses it" in RULE
    assert "separate comment" in SKILL


@pytest.mark.spec009_AC6
def test_the_designer_can_write_the_design_system_files_and_nothing_else() -> None:
    assert "tools: read, grep, glob, edit, write" in AGENT
    assert "design system files" in AGENT
    assert "never change tracked files" not in AGENT


@pytest.mark.spec009_AC7
def test_with_no_design_system_the_designer_says_so_and_proposes_a_minimal_one() -> None:
    for text in (SKILL, RULE):
        assert "no design system" in text
        assert "minimal" in text
    assert "cannot be found" in SKILL


@pytest.mark.spec009_AC7
def test_the_designer_never_invents_a_token_inside_a_screen() -> None:
    for text in (SKILL, RULE, AGENT):
        assert "never invent" in text


@pytest.mark.spec009_AC5
def test_the_template_shows_the_design_setting_with_an_example() -> None:
    text = (ROOT / "project-template" / ".harness" / "project.toml").read_text("utf-8")
    assert "\n[design]\n" in text
    assert '# system = ["docs/design/"]' in text


@pytest.mark.spec009_AC5
def test_the_setup_guide_explains_the_design_setting() -> None:
    text = (ROOT / "docs" / "setup-guide.md").read_text("utf-8")
    assert "[design]" in text
    assert 'system = ["docs/design/"]' in text
    assert "screens" in text


@pytest.mark.spec009_AC12
def test_the_designer_marks_its_screens_comment() -> None:
    assert "<!-- harness-design v1 project=<id> -->" in SKILL


@pytest.mark.spec009_AC12
@pytest.mark.parametrize("skill", ["tests", "qa"])
def test_later_steps_build_against_the_approved_design(skill: str) -> None:
    text = _text("skills", skill, "SKILL.md")
    assert "design approved" in text
    assert "version it links" in text
