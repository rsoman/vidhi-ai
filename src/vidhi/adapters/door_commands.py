"""Takes the container's requests for the harness's commands, a few at a time."""

import json
import threading
from collections.abc import Callable

from vidhi.core.box_commands import BoxAnswer, BoxCall, command_refusal, parse_call

# How many commands may run or wait at once; more are turned down.
AT_A_TIME = 8


class Commands:
    """The commands of one step, run one after another, and none once the step has ended."""

    def __init__(
        self, run: Callable[[BoxCall], BoxAnswer] | None, checking: threading.Semaphore
    ) -> None:
        """Take what runs a command, and the limit on requests being read."""
        self._run = run
        self._checking = checking
        self._places = threading.Semaphore(AT_A_TIME)
        self._one = threading.Lock()
        self._closed = threading.Event()

    def close(self) -> None:
        """Start no more commands."""
        self._closed.set()

    def answer(self, body: bytes) -> tuple[bytes, str]:
        """The answer to send back, or why the request is refused."""
        if not self._places.acquire(blocking=False):
            return b"", "Refused a command while too many were waiting."
        try:
            # Reading a large request takes much memory, so only a few are read at a time.
            with self._checking:
                call = parse_call(body)
            if call is None or self._run is None:
                return b"", "Refused a request for a command that could not be read."
            reason = command_refusal(call)
            if reason:
                return b"", reason
            with self._one:
                if self._closed.is_set():
                    return b"", "Refused a command after the step ended."
                said = self._run(call)
        finally:
            self._places.release()
        return json.dumps({"code": said.code, "out": said.out, "err": said.err}).encode(), ""
