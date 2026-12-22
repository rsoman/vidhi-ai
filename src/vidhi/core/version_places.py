"""The places in a project that name the harness version, found and changed in their text.

Only the version itself is replaced, so spacing, comments and line endings stay as written.
Plain functions on strings: no files.
"""

import json
import re
import tomllib
from dataclasses import dataclass
from typing import Any

from vidhi.core.json_text import value_span

# The harness's own repository, which the project's files name.
HARNESS_REPOSITORY = "rsoman/vidhi-ai"
# A workflow line that calls a harness workflow; group 1 is the version after "@". A line that
# starts with "#" is a comment and does not match.
USES = re.compile(
    rf"""(?m)^[ \t]*(?:-[ \t]+)?uses:[ \t]*["']?{re.escape(HARNESS_REPOSITORY)}/"""
    r"""[^\s"'@]+@([^\s"'#]+)"""
)
# The version line of the project's settings; group 1 is the version.
SETTINGS_VERSION = re.compile(r"""(?m)^[ \t]*vidhi_version[ \t]*=[ \t]*["']([^"'\n]*)["']""")
PIN_KEYS = ("extraKnownMarketplaces", "vidhi", "source")


class PlaceError(ValueError):
    """A version cannot be found or changed in a file; the message says why."""


@dataclass(frozen=True)
class Place:
    """One spot in a file that names the version.

    found is the text there today, and start and end say where it sits. prefix is what comes
    before the number in this kind of place ("v" or nothing).
    """

    file: str
    start: int
    end: int
    found: str
    prefix: str
    line: int

    def wanted(self, version: str) -> str:
        """The text this spot should hold for version."""
        return self.prefix + version


def _place(file: str, text: str, span: tuple[int, int], prefix: str) -> Place:
    """The place that covers span of text."""
    start, end = span
    line = text.count("\n", 0, start) + 1
    return Place(file, start, end, text[start:end], prefix, line)


def workflow_places(file: str, text: str) -> list[Place]:
    """Every call of a harness workflow in one workflow file."""
    return [_place(file, text, match.span(1), "v") for match in USES.finditer(text)]


def settings_place(file: str, text: str) -> Place:
    """The version line of .harness/project.toml."""
    try:
        data: Any = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise PlaceError(f"it is not valid TOML ({error}).") from None
    version = data.get("project", {}).get("vidhi_version")
    matches = list(SETTINGS_VERSION.finditer(text))
    if len(matches) != 1 or matches[0].group(1) != version:
        raise PlaceError('it needs exactly one line vidhi_version = "..." under [project].')
    return _place(file, text, matches[0].span(1), "")


def pin_place(file: str, text: str) -> Place | None:
    """The harness plugin's version in .claude/settings.json, or None when the file does not
    pin it."""
    try:
        data: Any = json.loads(text)
    except ValueError as error:
        raise PlaceError(f"it is not valid JSON ({error}).") from None
    try:
        source = data[PIN_KEYS[0]][PIN_KEYS[1]][PIN_KEYS[2]]
        repository, ref = source["repo"], source["ref"]
    except (KeyError, TypeError):
        return None
    if repository != HARNESS_REPOSITORY or not isinstance(ref, str):
        return None
    start, end = value_span(text, (*PIN_KEYS, "ref"))
    # The span includes the quotes, which stay.
    return _place(file, text, (start + 1, end - 1), "v")


def with_version(text: str, places: list[Place], version: str) -> str:
    """text with every place in it naming version."""
    # From the end, so that earlier positions stay right.
    for place in sorted(places, key=lambda place: place.start, reverse=True):
        text = text[: place.start] + place.wanted(version) + text[place.end :]
    return text
