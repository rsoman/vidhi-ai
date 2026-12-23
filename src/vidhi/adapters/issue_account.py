"""Keeps the interview's account of created issues in a temporary file."""

import contextlib
import logging
import sys
import tempfile
import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from vidhi.core.issue_account import ACCOUNT_VARIABLE, open_line

if sys.platform == "win32":
    import msvcrt

    def _try_lock(file: IO[bytes]) -> None:
        """Lock the file for this process; OSError when another holds it."""
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)

else:
    import fcntl

    def _try_lock(file: IO[bytes]) -> None:
        """Lock the file for this process; OSError when another holds it."""
        fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


# How long a line waits for another to be written, and how often it looks again.
LOCK_WAIT_SECONDS = 5.0
LOCK_RETRY_SECONDS = 0.02


@dataclass(frozen=True)
class AccountFile:
    """The account file of one interview."""

    path: Path

    @property
    def env(self) -> dict[str, str]:
        """The setting that tells the create command where the account is."""
        return {ACCOUNT_VARIABLE: str(self.path)}

    def read(self) -> str | None:
        """The account's text, or None when it is missing or cannot be read."""
        try:
            text = self.path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None
        # A line was lost: a line that cannot be read makes the reader say it is unsure.
        return text + "incomplete\n" if _marker(self.path).exists() else text


@contextmanager
def open_account() -> Generator[AccountFile]:
    """Start an account in a temporary folder, removed when the block ends."""
    with tempfile.TemporaryDirectory(prefix="vidhi-issues-", ignore_cleanup_errors=True) as folder:
        account = AccountFile(Path(folder) / "account.jsonl")
        append_to_account(account.path, open_line())
        yield account


def append_to_account(path: Path, line: str) -> None:
    """Add a line, one writer at a time. A line that cannot be added is never lost without a word:
    the account is marked incomplete, or removed when writing to it failed. Counting never stops
    the interview.
    """
    try:
        with account_lock(path):
            _write(path, line)
    except OSError as error:
        logging.getLogger(__name__).warning("The interview's account was not written: %s", error)
        _mark_incomplete(path)


@contextmanager
def account_lock(path: Path) -> Generator[None]:
    """Hold the lock that lets one process at a time add to the account, because two adding at
    once can lose a line on Windows. The system frees it when the process ends, however it ends."""
    with open(f"{path}.lock", "ab") as file:
        give_up = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            try:
                _try_lock(file)
                break
            except OSError:
                if time.monotonic() > give_up:
                    raise
                time.sleep(LOCK_RETRY_SECONDS)
        # Closing the file frees the lock.
        yield


def _write(path: Path, line: str) -> None:
    """Add the line. An account that cannot be written is removed, so a reader sees that."""
    try:
        with path.open("a", encoding="utf-8") as account:
            account.write(line)
    except OSError:
        # A folder in its place cannot be removed this way, and already reads as missing.
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
        raise


def _marker(path: Path) -> Path:
    """The file beside the account that says a line of it was lost."""
    return path.with_name(path.name + ".incomplete")


def _mark_incomplete(path: Path) -> None:
    """Say that a line was lost, keeping what the account already holds."""
    with contextlib.suppress(OSError):
        _marker(path).touch()
