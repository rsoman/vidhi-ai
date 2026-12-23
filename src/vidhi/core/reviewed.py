"""Whether a check has looked at the PR as it is now."""

from vidhi.core.markers import Marker


def looked_at(records: list[Marker], step: str, head: str) -> bool:
    """Whether this step has seen the current code: only a product page may have changed since."""
    return False


def work_began_at(records: list[Marker], step: str) -> str | None:
    """The PR's commit when the step's latest work began: its last run, or the first of the
    unfinished runs right before that one."""
    return None
