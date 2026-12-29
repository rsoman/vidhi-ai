"""The one way the harness runs a project's tests, for the red check and the fix proof."""

import time
from dataclasses import replace
from pathlib import Path
from types import TracebackType
from typing import Self

from vidhi.adapters.local_runs import run_file
from vidhi.config.env import environment
from vidhi.config.wiring import uses_containers
from vidhi.core.project import Runner
from vidhi.core.test_runs import (
    CHECK_SECONDS,
    FILE_SECONDS,
    INSTALL_SECONDS,
    OUT_OF_MEMORY,
    FileRun,
    stopped_check,
)
from vidhi.services.container_runs import ContainerRuns


class CheckRun:
    """One check: every test file it runs shares one time limit. On GitHub the files run in
    containers, elsewhere on this computer."""

    def __init__(
        self,
        *,
        image: str = "",
        file_seconds: int | None = None,
        check_seconds: int | None = None,
    ):
        """Start the clock for a check. image is the project's image for tests."""
        self._file_seconds = FILE_SECONDS if file_seconds is None else file_seconds
        self._check_seconds = CHECK_SECONDS if check_seconds is None else check_seconds
        self._end = time.monotonic() + self._check_seconds
        self._containers = ContainerRuns(image) if uses_containers() else None

    def __enter__(self) -> Self:
        """Use the check for a block of code."""
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Remove what the check made."""
        if self._containers:
            self._containers.close()

    def run(self, checkout: Path, runner: Runner, path: str) -> FileRun:
        """Run one test file from a checkout and return how it ended."""
        if self._containers:
            # Installing has its own limit, and its time comes off the check's.
            seconds = self._allowed(INSTALL_SECONDS)
            if not seconds:
                return stopped_check(self._check_seconds)
            problem = self._containers.prepare(checkout, runner, seconds=seconds)
            if problem:
                return self._as_stopped(problem, seconds, INSTALL_SECONDS)
        seconds = self._allowed(self._file_seconds)
        if not seconds:
            return stopped_check(self._check_seconds)
        if self._containers:
            result = self._containers.run_file(checkout, runner, path, seconds=seconds)
        else:
            result = run_file(checkout, runner, path, source=environment(), seconds=seconds)
        ended = self._as_stopped(result, seconds, self._file_seconds)
        if ended is result and (result.stopped or result.problem == OUT_OF_MEMORY):
            return replace(ended, one_file=True)
        return ended

    def _allowed(self, limit: int) -> int:
        """The seconds the next run may take: its own limit, or what is left of the check's."""
        return max(0, min(int(self._end - time.monotonic()), limit))

    def _as_stopped(self, result: FileRun, seconds: int, limit: int) -> FileRun:
        """Name the check's limit, when it and not the run's own limit is what ended the run."""
        if result.stopped and seconds < limit:
            return stopped_check(self._check_seconds)
        return result
