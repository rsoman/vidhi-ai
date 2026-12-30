"""The skills tell the team what to do with the size of a check and the early explanation check."""

from pathlib import Path

SKILLS = Path(__file__).parent.parent / "skills"
COMMAND = 'uvx --from "${CLAUDE_PLUGIN_ROOT}" harness-explanations check <pr>'


def words(skill: str) -> str:
    """A skill's text on one line."""
    return " ".join((SKILLS / skill / "SKILL.md").read_text(encoding="utf-8").split())


def test_the_review_and_qa_may_widen_a_scoped_check() -> None:
    """A fix that reaches beyond its findings is checked in full, and the report says so."""
    for skill in ("review", "qa"):
        text = words(skill)
        assert "Check scope" in text
        assert "reaches beyond" in text
        assert "do a full check instead" in text


def test_qa_carries_over_only_what_passed() -> None:
    """A criterion without a passing earlier sign-off is checked in full and named."""
    text = words("qa")
    assert "Carried over from" in text
    assert "did not pass is checked in full and named" in text
    assert "Run every automated test" in text


def test_the_build_and_fix_steps_run_the_early_explanation_check() -> None:
    """Commit, check, add what is named, then push."""
    for skill in ("implement", "fix"):
        text = words(skill)
        assert COMMAND in text
        assert "before you push" in text
        assert "add what it names" in text
