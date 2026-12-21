"""The [architecture-review] table of the project settings: where the architecture page is."""

from typing import Any, cast

DEFAULT_PAGE = "docs/system/architecture.md"
# Settings the harness once read and now ignores; the health check names them.
NO_LONGER_USED = ("remind_after",)


class ArchitectureSettingsError(Exception):
    """The [architecture-review] table is wrong; the message says what to change."""


def read_architecture_settings(value: object) -> dict[str, Any]:
    """The table as Project fields: architecture_page, optional. Old keys are ignored."""
    if not isinstance(value, dict):
        raise ArchitectureSettingsError("[architecture-review] must be a table.")
    table = cast(dict[str, Any], value)
    found: dict[str, Any] = {}
    if "page" in table:
        page = table["page"]
        if not isinstance(page, str) or not page.strip():
            raise ArchitectureSettingsError("[architecture-review] page must be a file path.")
        found["architecture_page"] = page.strip()
    return found


def unused_settings(value: object) -> list[str]:
    """The keys of the table the harness no longer reads, in the order they are listed above."""
    if not isinstance(value, dict):
        return []
    return [key for key in NO_LONGER_USED if key in cast(dict[str, Any], value)]
