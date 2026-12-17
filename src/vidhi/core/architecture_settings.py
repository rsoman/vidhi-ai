"""The [architecture-review] table of the project settings: the architecture page and how often the
harness reminds the owner that a review is due."""

from typing import Any, cast

DEFAULT_PAGE = "docs/system/architecture.md"
DEFAULT_EVERY = 10


class ArchitectureSettingsError(Exception):
    """The [architecture-review] table is wrong; the message says what to change."""


def read_architecture_settings(value: object) -> dict[str, Any]:
    """The table as Project fields: architecture_page and architecture_every, both optional.

    remind_after must be a whole number of 1 or more (a flag such as true is not one), so a typo
    cannot switch the reminder off by accident or make it fire on every merge. A missing key keeps
    its default.
    """
    if not isinstance(value, dict):
        raise ArchitectureSettingsError("[architecture-review] must be a table.")
    table = cast(dict[str, Any], value)
    found: dict[str, Any] = {}
    if "page" in table:
        page = table["page"]
        if not isinstance(page, str) or not page.strip():
            raise ArchitectureSettingsError("[architecture-review] page must be a file path.")
        found["architecture_page"] = page.strip()
    if "remind_after" in table:
        every = table["remind_after"]
        if isinstance(every, bool) or not isinstance(every, int) or every < 1:
            raise ArchitectureSettingsError("[architecture-review] remind_after must be 1 or more.")
        found["architecture_every"] = every
    return found
