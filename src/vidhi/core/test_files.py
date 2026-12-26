"""Which files are tests, and which kind of test each one is. Plain functions on paths."""

from collections.abc import Sequence
from fnmatch import fnmatchcase
from pathlib import PurePosixPath

from vidhi.core.runners import DEFAULT_FILES, Runner


def kind_for(path: str, runners: Sequence[Runner]) -> Runner | None:
    """The first kind of test whose folder holds the file and whose file names fit it."""
    return next((r for r in runners if _under(path, r.prefix) and _named(path, r.files)), None)


def is_test_name(path: str, runners: Sequence[Runner]) -> bool:
    """Whether the file has a test's name, in whatever folder it is."""
    return _named(path, looked_for(runners))


def looked_for(runners: Sequence[Runner]) -> tuple[str, ...]:
    """Every file name that counts as a test, in the order the settings give them."""
    if not runners:
        return DEFAULT_FILES
    return tuple(dict.fromkeys(name for runner in runners for name in runner.files))


def _named(path: str, patterns: Sequence[str]) -> bool:
    """Whether the file's name fits one of the patterns."""
    name = PurePosixPath(path).name
    return any(fnmatchcase(name, pattern) for pattern in patterns)


def _under(path: str, prefix: str) -> bool:
    """Whether the file is inside the folder."""
    folder = PurePosixPath(prefix).parts
    return PurePosixPath(path).parts[: len(folder)] == folder
