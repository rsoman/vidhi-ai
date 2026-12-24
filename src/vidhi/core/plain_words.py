"""The plain words a reviewer writes with a finding, so its issue can be read by anyone."""

import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from typing import Any, cast

# The most characters of one entry, so a list of findings still fits in one comment.
LONGEST = 300
# A heading or code mark at the start, which would change the layout of the issue.
LAYOUT_MARK = re.compile(r"^(?:\s|#+|`{3,}|~{3,})+")


@dataclass(frozen=True)
class PlainWords:
    """A title and one entry for each part of an issue; "" for what nobody wrote."""

    title: str = ""
    in_short: str = ""
    what_happens: str = ""
    why_it_matters: str = ""
    what_should_happen: str = ""
    done_when: str = ""

    def by_part(self) -> dict[str, str]:
        """Each entry under the name of the issue part it fills."""
        return {PART_NAMES[key]: value for key, value in asdict(self).items() if key != "title"}


# The issue part each entry fills, and the name of its line in an architecture report.
PART_NAMES = {
    "title": "Title",
    "in_short": "In short",
    "what_happens": "What happens today",
    "why_it_matters": "Why it matters",
    "what_should_happen": "What should happen",
    "done_when": "Done when",
}


def read_plain_words(data: object) -> PlainWords:
    """The plain words in this JSON data, each on one line and cut to the limit."""
    if not isinstance(data, dict):
        raise ValueError("plain must be an object")
    entries = cast(dict[str, Any], data)
    unknown = set(entries) - {item.name for item in fields(PlainWords)}
    if unknown:
        raise ValueError(f"Unknown plain words: {', '.join(sorted(unknown))}")
    if not all(isinstance(value, str) for value in entries.values()):
        raise ValueError("Every plain word entry must be text")
    return PlainWords(**{key: _tidy(value) for key, value in entries.items()})


def words_of_report(lines: Mapping[str, str]) -> PlainWords:
    """The plain words among the `- Name: value` lines of one report finding."""
    return read_plain_words({key: lines.get(name, "") for key, name in PART_NAMES.items()})


def _tidy(text: str) -> str:
    """One line of at most the longest length, with no heading or code mark in front."""
    return LAYOUT_MARK.sub("", " ".join(text.split()))[:LONGEST]
