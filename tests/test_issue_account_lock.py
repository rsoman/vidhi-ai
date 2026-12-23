"""Lines added to the interview's account at the same instant are all kept."""

import subprocess
import sys
import threading
from pathlib import Path

import pytest

from vidhi.adapters import issue_account
from vidhi.adapters.issue_account import AccountFile, account_lock, append_to_account
from vidhi.core.issue_account import (
    UNREADABLE,
    IssueAccount,
    asked_line,
    created_line,
    open_line,
    read_account,
)

# A process of its own, as each create command is: it waits for the others, then adds its lines.
WRITER = """
import sys, time
from pathlib import Path
from vidhi.adapters.issue_account import append_to_account
from vidhi.core.issue_account import asked_line

while not Path(sys.argv[3]).exists():
    time.sleep(0.001)
for number in range(50):
    append_to_account(Path(sys.argv[1]), asked_line(f"{sys.argv[2]}-{number}"))
"""

# A process that takes the lock and dies holding it, as a killed command would.
KILLED = """
import os, sys
from pathlib import Path
from vidhi.adapters.issue_account import account_lock

with account_lock(Path(sys.argv[1])):
    os._exit(0)
"""


def account(tmp_path: Path) -> Path:
    """An account that was just opened."""
    path = tmp_path / "account.jsonl"
    path.write_text(open_line() + asked_line("x") + created_line("x", 41), encoding="utf-8")
    return path


def read(path: Path) -> IssueAccount:
    """What the interview would learn from the account."""
    return read_account(AccountFile(path).read())


@pytest.mark.spec044_AC2
def test_a_line_waits_while_another_is_being_added(tmp_path: Path) -> None:
    path = account(tmp_path)
    before = path.read_text(encoding="utf-8")
    with account_lock(path):
        writer = threading.Thread(target=append_to_account, args=(path, asked_line("a")))
        writer.start()
        writer.join(0.3)
        assert path.read_text(encoding="utf-8") == before
    writer.join(5)
    assert path.read_text(encoding="utf-8") == before + asked_line("a")


@pytest.mark.spec044_AC2
def test_a_writer_that_dies_holding_the_lock_blocks_no_one(tmp_path: Path) -> None:
    path = account(tmp_path)
    subprocess.run([sys.executable, "-c", KILLED, str(path)], check=True, timeout=30)
    append_to_account(path, asked_line("a"))
    assert read(path).known == (41,)
    assert asked_line("a") in path.read_text(encoding="utf-8")


@pytest.mark.spec044_AC10
def test_a_lock_that_is_not_freed_keeps_the_known_issues_and_says_unsure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = account(tmp_path)
    monkeypatch.setattr(issue_account, "LOCK_WAIT_SECONDS", 0.2)
    with account_lock(path):
        append_to_account(path, asked_line("a"))
    assert read(path).known == (41,)
    assert UNREADABLE in read(path).unsure


@pytest.mark.spec044_AC10
def test_a_lost_line_is_reported_when_the_account_cannot_be_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = account(tmp_path)

    def refuse(*_args: object, **_kwargs: object) -> None:
        """Fail the way a file held by another program does."""
        raise OSError("in use")

    with monkeypatch.context() as broken:
        broken.setattr(Path, "open", refuse)
        broken.setattr(Path, "unlink", refuse)
        append_to_account(path, asked_line("a"))
    assert UNREADABLE in read(path).unsure


@pytest.mark.spec044_AC2
def test_processes_that_add_at_once_lose_no_line(tmp_path: Path) -> None:
    path = tmp_path / "account.jsonl"
    path.write_text(open_line(), encoding="utf-8")
    go = tmp_path / "go"
    writers = [
        subprocess.Popen([sys.executable, "-c", WRITER, str(path), str(name), str(go)])
        for name in range(6)
    ]
    go.write_text("", encoding="utf-8")
    assert [writer.wait(60) for writer in writers] == [0] * 6
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    expected = {asked_line(f"{name}-{number}") for name in range(6) for number in range(50)}
    assert sorted(lines[1:]) == sorted(expected)
