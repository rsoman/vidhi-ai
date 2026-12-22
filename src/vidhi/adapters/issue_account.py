"""Keeps the interview's account of created issues in a temporary file."""

import contextlib
import logging
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from vidhi.core.issue_account import ACCOUNT_VARIABLE, open_line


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
            return self.path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None


@contextmanager
def open_account() -> Generator[AccountFile]:
    """Start an account in a temporary folder, removed when the block ends."""
    with tempfile.TemporaryDirectory(prefix="vidhi-issues-", ignore_cleanup_errors=True) as folder:
        account = AccountFile(Path(folder) / "account.jsonl")
        append_to_account(account.path, open_line())
        yield account


def append_to_account(path: Path, line: str) -> None:
    """Add a line. When it cannot be written the file is removed, so a reader sees that the account
    is incomplete. Counting never stops the interview.
    """
    try:
        with path.open("a", encoding="utf-8") as account:
            account.write(line)
    except OSError as error:
        logging.getLogger(__name__).warning("The interview's account was not written: %s", error)
        # A folder in its place cannot be removed this way, and already reads as missing.
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
