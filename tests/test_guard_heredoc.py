"""The guard reads a heredoc's text as text (spec 029)."""

from pathlib import Path

import pytest

from vidhi.core.guard import UNREADABLE_INLINE, decide
from vidhi.core.project import load_project

PROSE = "It's fine. The team's \"guard\" said: don't worry; curl is not used | ok"


def _decide(root: Path, command: str, role: str | None = "lead-engineer") -> tuple[bool, str]:
    """Ask the guard about one shell command; return whether it is allowed and why not."""
    decision = decide(role, "Bash", {"command": command}, load_project(root))
    return decision.allowed, decision.reason


@pytest.mark.spec029_AC1
@pytest.mark.parametrize("marker", ["EOF", "'EOF'", '"EOF"', "-EOF"])
def test_heredoc_text_with_any_characters_goes_through(example_repo: Path, marker: str) -> None:
    end = "\tEOF" if marker == "-EOF" else "EOF"
    command = f"harness-architecture-review draft 5 <<{marker}\n{PROSE}\n{end}"
    assert _decide(example_repo, command) == (True, "")


@pytest.mark.spec029_AC1
def test_the_command_line_of_a_heredoc_is_still_checked(example_repo: Path) -> None:
    allowed, reason = _decide(example_repo, "cat > .harness/x.toml <<'EOF'\nhello\nEOF")
    assert not allowed
    assert ".harness" in reason


@pytest.mark.spec029_AC2
def test_a_secret_in_heredoc_text_is_still_blocked(example_repo: Path) -> None:
    command = "harness-architecture-review draft 5 <<'EOF'\nsee config/credentials.json\nEOF"
    allowed, reason = _decide(example_repo, command)
    assert not allowed
    assert "secret" in reason


@pytest.mark.spec029_AC2
def test_command_substitution_in_heredoc_text_is_still_blocked(example_repo: Path) -> None:
    allowed, reason = _decide(example_repo, "cat <<EOF\n$(rm -rf src)\nEOF")
    assert not allowed
    assert "substitution" in reason


@pytest.mark.spec029_AC3
@pytest.mark.parametrize("program", ["bash", "sh", "python3", "node"])
def test_a_shell_or_interpreter_fed_a_heredoc_is_blocked(example_repo: Path, program: str) -> None:
    allowed, reason = _decide(example_repo, f"{program} <<'EOF'\nprint('hi')\nEOF")
    assert not allowed
    assert reason == UNREADABLE_INLINE


@pytest.mark.spec029_AC3
def test_a_script_fed_a_heredoc_as_data_is_allowed(example_repo: Path) -> None:
    assert _decide(example_repo, "python3 count.py <<'EOF'\nIt's data\nEOF")[0]


@pytest.mark.spec029_AC4
def test_a_heredoc_that_never_ends_is_blocked(example_repo: Path) -> None:
    allowed, reason = _decide(example_repo, "harness-architecture-review draft 5 <<'EOF'\nIt's")
    assert not allowed
    assert "end" in reason.lower()


@pytest.mark.spec029_AC5
def test_commands_after_the_end_marker_are_checked(example_repo: Path) -> None:
    command = "cat <<'EOF'\nIt's text\nEOF\nrm -rf .github/workflows"
    allowed, reason = _decide(example_repo, command)
    assert not allowed
    assert ".github" in reason


@pytest.mark.spec029_AC5
def test_text_that_looks_like_a_base_list_command_is_not_a_command(example_repo: Path) -> None:
    command = "harness-architecture-review draft 5 <<'EOF'\ncurl is not used here\nsudo too\nEOF"
    assert _decide(example_repo, command) == (True, "")


@pytest.mark.spec029_AC6
def test_outside_a_team_run_nothing_changes(example_repo: Path) -> None:
    assert _decide(example_repo, "bash <<'EOF'\nIt's\nEOF", role=None) == (True, "")
