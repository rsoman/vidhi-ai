"""The architecture review splits the files across reading helpers (spec 031)."""

from pathlib import Path

import pytest

from vidhi.core.run_record import Usage

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "architecture-review" / "SKILL.md"
READER = ROOT / "agents" / "architecture-reader.md"


def _skill() -> str:
    """The architecture review skill, as the lead engineer reads it."""
    return SKILL.read_text(encoding="utf-8")


def _reader() -> str:
    """The helper's agent file."""
    return READER.read_text(encoding="utf-8")


@pytest.mark.spec031_AC1
def test_the_skill_splits_the_files_into_groups_for_helpers() -> None:
    text = _skill()
    assert "vidhi:architecture-reader" in text
    assert "group" in text
    assert "read the ones that matter most" not in text, "a partial read is no longer the plan"


@pytest.mark.spec031_AC2
def test_each_helper_reads_its_whole_group_and_returns_notes_and_files_read() -> None:
    text = _reader()
    assert "name: architecture-reader" in text
    assert "every file in your group" in text
    assert "Evidence" in text
    assert "Files read:" in text


@pytest.mark.spec031_AC3
def test_the_lead_writes_the_one_report_from_the_notes() -> None:
    text = _skill()
    assert "from the helpers' notes" in text
    assert "Helpers do not write the report" in text


@pytest.mark.spec031_AC4
def test_files_of_an_unfinished_helper_are_not_read() -> None:
    text = _skill()
    assert "did not finish" in text
    assert "count as not read" in text


@pytest.mark.spec031_AC5
def test_helpers_have_only_reading_tools() -> None:
    header = _reader().split("---", 2)[1]
    tools_line = next(line for line in header.splitlines() if line.startswith("tools:"))
    tools = {tool.strip() for tool in tools_line.removeprefix("tools:").split(",")}
    assert tools == {"Read", "Grep", "Glob"}


@pytest.mark.spec031_AC6
def test_the_run_record_counts_the_helpers_tokens_and_cost() -> None:
    """Claude Code lists a helper's tokens under modelUsage and adds its cost to the total."""
    result = {
        "num_turns": 9,
        "duration_ms": 61_000,
        "total_cost_usd": 1.5,
        "modelUsage": {
            "claude-sonnet-5-5": {"inputTokens": 100, "outputTokens": 10},
            "claude-haiku-5-5": {"inputTokens": 40, "outputTokens": 4},
        },
    }
    usage = Usage.from_result(result)
    assert (usage.input, usage.output, usage.est_usd) == (140, 14, 1.5)
