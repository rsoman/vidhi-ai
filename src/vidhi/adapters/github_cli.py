"""Calls GitHub through the owner's gh command, so the harness never holds the owner's token."""

import json
import re
import subprocess
from dataclasses import dataclass
from typing import Any, Protocol

from vidhi.core.secret_scan import mask

# gh prints "... (HTTP 404)" at the end of an error; group 1 is the status.
HTTP_STATUS = re.compile(r"\(HTTP (\d{3})\)")


class AppCheckError(Exception):
    """The agent App check could not run; the message says why."""


@dataclass(frozen=True)
class GhResult:
    """One `gh api` answer: ok and the parsed JSON, or the HTTP status (when known) and gh's
    error text."""

    ok: bool
    status: int | None
    data: Any
    error: str


class Gh(Protocol):
    """One GitHub REST call through the owner's sign-in. GhCli in real use, a fake in tests."""

    def api(self, method: str, path: str, body: dict[str, Any] | None = None) -> GhResult:
        """Call `method path` (path without a leading slash) with an optional JSON body."""
        ...


class GhCli:
    """Sends GitHub calls through gh, using the owner's sign-in."""

    def api(self, method: str, path: str, body: dict[str, Any] | None = None) -> GhResult:
        """Run one gh call and return its result. A missing gh counts as a refusal."""
        command = ["gh", "api", "-X", method, "-H", "Accept: application/vnd.github+json", path]
        payload = None
        if body is not None:
            # The body is passed as input, so no value shows in the list of running programs.
            command += ["--input", "-"]
            payload = json.dumps(body)
        try:
            # gh prints UTF-8 on every platform, and the body goes to it the same way. Without
            # the encoding, Windows would read gh's answers with its code page.
            result = subprocess.run(  # noqa: S603 (fixed command, values only as arguments)
                command,
                input=payload,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        except OSError:
            return GhResult(False, None, None, "gh is not installed or not on PATH")
        if result.returncode != 0:
            error = (result.stderr or result.stdout).strip().removeprefix("gh: ")
            found = HTTP_STATUS.search(error)
            return GhResult(False, int(found.group(1)) if found else None, None, error)
        try:
            data: Any = json.loads(result.stdout) if result.stdout.strip() else None
        except ValueError:
            data = None
        return GhResult(True, 200, data, "")


def reason(result: GhResult) -> str:
    """gh's error text, masked in case it quotes a token or key, on one line."""
    return mask(result.error).replace("\n", " ").strip() or "no reason given"
