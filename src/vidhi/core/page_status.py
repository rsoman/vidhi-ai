"""Works out which product page rows a finished PR turns into built."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PageStatus:
    """The pages to change with their new text, the rows that changed, and what to tell the owner
    about the rows that did not."""

    pages: dict[str, str] = field(default_factory=dict[str, str])
    changed: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


def mark_built(pages: dict[str, str], *, specs: list[str], bug: int | None) -> PageStatus:
    """The pages with the rows of these specs, and of the bug issue, marked as built."""
    return PageStatus()
