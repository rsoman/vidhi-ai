"""What a test run the harness starts can come to, and the limits it runs under."""

from dataclasses import dataclass

# How long one test file may run, and one check with all its files.
FILE_SECONDS = 10 * 60
CHECK_SECONDS = 25 * 60
# How long installing what the tests need may take.
INSTALL_SECONDS = 15 * 60
# What a test container may use.
MEMORY = "4g"
PROCESSES = 512
# The largest test report the harness reads.
REPORT_BYTES = 10 * 1024 * 1024
NOT_A_FILE = "The test report was not read: it is not an ordinary file."
TOO_LARGE = "The test report was not read: it is larger than 10 MB."
OUT_OF_MEMORY = "The test run was stopped: it used more than 4 GB of memory."
NO_IMAGE = "No test image is set. Name one in the project settings; the setup guide says how."
NO_DIGEST = (
    'The test image "{image}" has no digest. Run the setup command (harness-init) to add it.'
)
NO_CONTAINERS = (
    "Containers are not available on this machine, so no test was run. Run the step where Docker "
    "works."
)
NOT_FETCHED = (
    "The test image {image} could not be fetched, so no test was run. Check its name and digest."
)
NO_GIT = "The test image {image} has no git, so no test was run. Name an image that has it."
INSTALL_FAILED = (
    "The install command failed, so no test was run. Fix the command in the project settings."
)
NOT_RUN = "The test command could not be run in the container, so no test was judged."
NO_SERVICE_DIGEST = (
    'The service image "{image}" has no digest. Run the setup command (harness-init) to add it.'
)
SERVICE_NOT_FETCHED = (
    'The image of the service "{name}" could not be fetched, so no test was run. Check its name '
    "and digest."
)
SERVICE_NOT_READY = (
    'The service "{name}" was not ready after {time}, so no test was run. Check its ready '
    "command and its values."
)
SERVICE_STOPPED = (
    'The service "{name}" stopped, so no test was run. Check the values it starts with, and that '
    "no other service uses its port."
)
SERVICE_OUT_OF_MEMORY = 'The service "{name}" used more than 4 GB of memory, so no test was run.'
# The exit code docker uses when it, not the command in the container, failed.
DOCKER_FAILED = 125
# From this exit code up, a command could not be started or was killed, so it judged nothing.
NO_VERDICT_FROM = 126
NOT_A_TEST_FILE = "{path} is not an ordinary file inside the repository, so it was not run."


@dataclass(frozen=True)
class FileRun:
    """How one test file's run ended: whether the tool passed it, its report when there is one,
    the problem that means nothing can be judged, whether that problem is a time limit, and
    whether it is a limit that this one file reached."""

    passed: bool
    report: str | None = None
    problem: str = ""
    stopped: bool = False
    one_file: bool = False


def stopped_file(seconds: int) -> FileRun:
    """A run stopped because one file took too long."""
    said = f"The test run was stopped after {duration_words(seconds)}."
    return FileRun(False, problem=said, stopped=True)


def stopped_check(seconds: int) -> FileRun:
    """A run stopped because the whole check took too long."""
    said = f"The test run was stopped after {duration_words(seconds)} in all."
    return FileRun(False, problem=said, stopped=True)


def duration_words(seconds: int) -> str:
    """The time in words, in minutes when it is whole minutes."""
    count, word = seconds, "second"
    if seconds and seconds % 60 == 0:
        count, word = seconds // 60, "minute"
    return f"{count} {word}" if count == 1 else f"{count} {word}s"
