"""Lines added to the interview's account at the same instant are all kept."""

import subprocess
import sys
import threading
from pathlib import Path

import pytest

from vidhi.adapters import issue_account
from vidhi.adapters.issue_account import AccountFile, append_to_account
from vidhi.core.issue_account import UNREADABLE, asked_line, open_line, read_account

# A process of its own, as each create command is: it adds its lines to the shared account.
WRITER = """
import sys
from pathlib import Path
from vidhi.adapters.issue_account import AccountFile, append_to_account
from vidhi.core.issue_account import asked_line

for number in range(50):
    append_to_account(Path(sys.argv[1]), asked_line(f"{sys.argv[2]}-{number}"))
"""


def account(tmp_path: Path) -> Path:
    """An account that was just opened."""
    path = tmp_path / "account.jsonl"
    path.write_text(open_line(), encoding="utf-8")
    return path


def lock_of(path: Path) -> Path:
    """The lock file that stands beside the account while a line is added."""
    return path.with_name(path.name + ".lock")


@pytest.mark.spec044_AC2
def test_a_line_waits_while_another_is_being_added(tmp_path: Path) -> None:
    path = account(tmp_path)
    lock_of(path).write_text("", encoding="utf-8")
    writer = threading.Thread(target=append_to_account, args=(path, asked_line("a")))
    writer.start()
    writer.join(0.3)
    assert path.read_text(encoding="utf-8") == open_line()
    lock_of(path).unlink()
    writer.join(5)
    assert path.read_text(encoding="utf-8") == open_line() + asked_line("a")
    assert not lock_of(path).exists()


@pytest.mark.spec044_AC10
def test_a_lock_that_stays_leaves_the_account_incomplete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = account(tmp_path)
    lock_of(path).write_text("", encoding="utf-8")
    monkeypatch.setattr(issue_account, "LOCK_WAIT_SECONDS", 0.2)
    append_to_account(path, asked_line("a"))
    assert UNREADABLE in read_account(AccountFile(path).read()).unsure
    assert not path.exists()


@pytest.mark.spec044_AC10
def test_the_lock_is_freed_when_the_line_cannot_be_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = account(tmp_path)

    def refuse(*_args: object, **_kwargs: object) -> None:
        """Fail the way a full disk does."""
        raise OSError("no space left")

    monkeypatch.setattr(Path, "open", refuse)
    append_to_account(path, asked_line("a"))
    assert not lock_of(path).exists()


@pytest.mark.spec044_AC2
def test_processes_that_add_at_once_lose_no_line(tmp_path: Path) -> None:
    path = account(tmp_path)
    writers = [
        subprocess.Popen([sys.executable, "-c", WRITER, str(path), str(name)]) for name in range(6)
    ]
    assert [writer.wait(60) for writer in writers] == [0] * 6
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    expected = {asked_line(f"{name}-{number}") for name in range(6) for number in range(50)}
    assert sorted(lines[1:]) == sorted(expected)
