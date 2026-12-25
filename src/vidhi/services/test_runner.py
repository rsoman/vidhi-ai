"""The one way the harness runs a project's tests, for the red check and the fix proof."""

import time
from pathlib import Path

from vidhi.adapters.local_runs import run_file
from vidhi.config.env import environment
from vidhi.core.project import Runner
from vidhi.core.test_runs import CHECK_SECONDS, FILE_SECONDS, FileRun, stopped_check


class CheckRun:
    """One check: every test file it runs shares one time limit."""

    def __init__(self, *, file_seconds: int | None = None, check_seconds: int | None = None):
        """Start the clock for a check."""
        self._file_seconds = FILE_SECONDS if file_seconds is None else file_seconds
        self._check_seconds = CHECK_SECONDS if check_seconds is None else check_seconds
        self._end = time.monotonic() + self._check_seconds

    def run(self, checkout: Path, runner: Runner, path: str) -> FileRun:
        """Run one test file from a checkout and return how it ended."""
        left = int(self._end - time.monotonic())
        if left <= 0:
            return stopped_check(self._check_seconds)
        seconds = min(left, self._file_seconds)
        result = run_file(checkout, runner, path, source=environment(), seconds=seconds)
        if result.problem and seconds < self._file_seconds:
            return stopped_check(self._check_seconds)
        return result
