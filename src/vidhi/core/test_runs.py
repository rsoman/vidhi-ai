"""What a test run the harness starts can come to, and the limits it runs under."""

from dataclasses import dataclass

# How long one test file may run, and one check with all its files.
FILE_SECONDS = 10 * 60
CHECK_SECONDS = 25 * 60
# The largest test report the harness reads.
REPORT_BYTES = 10 * 1024 * 1024
NOT_A_FILE = "The test report was not read: it is not an ordinary file."
TOO_LARGE = "The test report was not read: it is larger than 10 MB."


@dataclass(frozen=True)
class FileRun:
    """How one test file's run ended: whether the tool passed it, its report when there is one,
    the problem that means nothing can be judged, and whether that problem is a time limit."""

    passed: bool
    report: str | None = None
    problem: str = ""
    stopped: bool = False


def stopped_file(seconds: int) -> FileRun:
    """A run stopped because one file took too long."""
    said = f"The test run was stopped after {_duration(seconds)}."
    return FileRun(False, problem=said, stopped=True)


def stopped_check(seconds: int) -> FileRun:
    """A run stopped because the whole check took too long."""
    said = f"The test run was stopped after {_duration(seconds)} in all."
    return FileRun(False, problem=said, stopped=True)


def _duration(seconds: int) -> str:
    """The time in words, in minutes when it is whole minutes."""
    count, word = seconds, "second"
    if seconds and seconds % 60 == 0:
        count, word = seconds // 60, "minute"
    return f"{count} {word}" if count == 1 else f"{count} {word}s"
