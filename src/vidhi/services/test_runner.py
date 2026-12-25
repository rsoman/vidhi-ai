"""The one way the harness runs a project's tests, for the red check and the fix proof."""

import time
from pathlib import Path
from types import TracebackType
from typing import Self

from vidhi.adapters.local_runs import run_file
from vidhi.config.env import environment
from vidhi.config.wiring import uses_containers
from vidhi.core.project import Runner
from vidhi.core.test_runs import CHECK_SECONDS, FILE_SECONDS, FileRun, stopped_check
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
        left = int(self._end - time.monotonic())
        if left <= 0:
            return stopped_check(self._check_seconds)
        seconds = min(left, self._file_seconds)
        if self._containers:
            result = self._containers.run_file(checkout, runner, path, seconds=seconds)
        else:
            result = run_file(checkout, runner, path, source=environment(), seconds=seconds)
        if result.stopped and seconds < self._file_seconds:
            return stopped_check(self._check_seconds)
        return result
