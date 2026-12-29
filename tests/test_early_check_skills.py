"""The tests step and the test review tell the team what to do about broken tests."""

from pathlib import Path

SKILLS = Path(__file__).parent.parent / "skills"
QUESTION = "would code that meets the criterion pass it"


def words(skill: str) -> str:
    """A skill's text on one line."""
    return " ".join((SKILLS / skill / "SKILL.md").read_text(encoding="utf-8").split())


def test_the_tests_step_runs_the_early_check() -> None:
    """Save first, check, fix, at most 3 times, and say why when it is not clean."""
    text = words("tests")
    command = 'uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-new-tests check <pr>'
    assert command in text
    assert "Commit and push before the first check" in text
    assert "at most 3 times" in text
    assert "never change a test for a line under `Not judged:`" in text
    assert "say why in a comment" in text


def test_the_tests_step_asks_whether_each_test_could_pass() -> None:
    """The engineer asks before finishing, and puts such a test right."""
    text = words("tests")
    assert QUESTION in text
    assert "against the code that reads it" in text
    assert "put it right" in text


def test_the_test_review_asks_whether_each_test_could_pass() -> None:
    """The lead engineer asks too, and such a test blocks."""
    text = words("review-tests")
    assert QUESTION in text
    assert "against the code that reads it" in text
    assert "A test that no correct code could pass is a blocking finding" in text
