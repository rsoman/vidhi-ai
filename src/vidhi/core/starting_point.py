"""Where a project is when the guided setup starts."""

import re
from enum import Enum

ON_GITHUB = re.compile(r"github\.com[:/]")


class Start(Enum):
    """The cases setup tells apart."""

    EMPTY = "empty"
    NOT_ON_GITHUB = "not on github"
    ON_GITHUB = "on github"
    OTHER_HOST = "other host"


def starting_point(remote: str, *, empty: bool, commits: bool) -> Start:
    """The case, from the remote's address ("" when there is none), whether the folder is empty
    and whether it has commits."""
    if remote:
        return Start.ON_GITHUB if ON_GITHUB.search(remote) else Start.OTHER_HOST
    return Start.EMPTY if empty and not commits else Start.NOT_ON_GITHUB
