"""Unit tests for the interview's account, its guard rule and the create command's edges."""

from pathlib import Path

import pytest

from vidhi.adapters.issue_account import append_to_account, open_account
from vidhi.cli import issue
from vidhi.core.interview_guard import interview_refusal
from vidhi.core.issue_account import (
    UNREADABLE,
    asked_line,
    created_line,
    open_line,
    read_account,
)


@pytest.mark.spec044_AC4
@pytest.mark.parametrize("line", ["[1]", '{"event": "other"}', '{"event": "asked"}'])
def test_a_line_that_is_no_known_event_makes_the_account_unreadable(line: str) -> None:
    account = read_account(open_line() + line + "\n")
    assert account.unsure == (UNREADABLE,)


@pytest.mark.spec044_AC3
def test_the_known_numbers_are_sorted_and_unique() -> None:
    text = open_line()
    for ask, number in (("a", 43), ("b", 41), ("c", 43)):
        text += asked_line(ask) + created_line(ask, number)
    assert read_account(text).known == (41, 43)
    assert read_account(text).unsure == ()


@pytest.mark.spec044_AC7
def test_an_account_that_cannot_be_written_is_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "account.jsonl"
    path.write_text(open_line(), encoding="utf-8")

    def refuse(*_args: object, **_kwargs: object) -> None:
        """Fail the way a full disk does."""
        raise OSError("no space left")

    monkeypatch.setattr(Path, "open", refuse)
    append_to_account(path, asked_line("a"))
    assert not path.exists()


@pytest.mark.spec044_AC2
def test_the_account_starts_open_and_is_removed_afterwards() -> None:
    with open_account() as account:
        assert account.read() == open_line()
    assert account.read() is None


@pytest.mark.spec044_AC1
@pytest.mark.parametrize(
    "command",
    [
        "gh issue new --title x",
        "cd .. && gh -R acme/example issue create --title x",
        "bash -lc 'gh issue create --title x'",
        "gh api \\\n  repos/acme/example/issues -f title=x",
        "gh api -XPOST /repos/{owner}/{repo}/issues",
        "gh issue create --title 'it's'",
    ],
)
def test_other_spellings_of_creating_an_issue_are_refused(command: str) -> None:
    assert interview_refusal("Bash", {"command": command})


@pytest.mark.spec044_AC1
@pytest.mark.parametrize(
    "command",
    [
        "uv run harness-issue create --title 'Refuse gh issue create' <<'EOF'\nbody\nEOF",
        "uv run harness-issue create --title x <<'EOF'\nRun `gh issue create` by hand.\nEOF",
        "gh api repos/acme/example/issues -X GET -f state=open",
        "gh issue list --search create",
        "gh api repos/acme/example/issues\ngh api repos/acme/example/issues/7/comments -f body=x",
    ],
)
def test_text_that_only_mentions_creating_an_issue_is_allowed(command: str) -> None:
    assert interview_refusal("Bash", {"command": command}) is None


@pytest.mark.spec044_AC1
@pytest.mark.parametrize("tool", ["mcp__github__create_issue_comment", "Read"])
def test_tools_that_create_no_issue_are_allowed(tool: str) -> None:
    assert interview_refusal(tool, {"command": "gh issue create"}) is None


@pytest.mark.spec044_AC2
@pytest.mark.parametrize(
    ("words", "said"),
    [(["create"], "not created"), (["create", "--title", "x"], "harness-step issue")],
)
def test_the_command_refuses_before_sending(
    words: list[str],
    said: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("VIDHI_ISSUE_ACCOUNT", raising=False)
    monkeypatch.setattr("sys.argv", ["harness-issue", *words])
    with pytest.raises(SystemExit) as ended:
        issue.main()
    assert ended.value.code == 2
    assert said in capsys.readouterr().err
