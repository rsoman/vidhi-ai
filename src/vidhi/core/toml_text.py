"""Changes one setting in the text of a TOML file, keeping everything else as it was written."""

import json
import re
import tomllib
from dataclasses import dataclass
from typing import Any, cast


@dataclass(frozen=True)
class Setting:
    """One value to set: in a [table], or in the number-th [[table]] of that name."""

    table: str
    key: str
    value: str | list[str]
    number: int = 0


def set_setting(text: str, setting: Setting) -> str:
    """The text with the setting set. Raises ValueError when that cannot be done without changing
    anything else."""
    lines = text.splitlines(keepends=True)
    headers = (f"[{setting.table}]", f"[[{setting.table}]]")
    found = [at for at, line in enumerate(lines) if line.split("#")[0].strip() in headers]
    entry = f"{setting.key} = {json.dumps(setting.value)}\n"
    if setting.number >= len(found):
        # Only a plain table that is missing altogether is added.
        if found or setting.number:
            raise ValueError(f"There is no [{setting.table}] to change.")
        changed = text.rstrip("\n") + f"\n\n[{setting.table}]\n{entry}"
    else:
        start = found[setting.number] + 1
        end = next((at for at in range(start, len(lines)) if lines[at].startswith("[")), len(lines))
        name = re.compile(rf"{setting.key}\s*=")
        old = next((at for at in range(start, end) if name.match(lines[at])), None)
        if old is None:
            lines.insert(start, entry)
        else:
            lines[old] = entry.rstrip("\n") + _comment(lines[old]) + "\n"
        changed = "".join(lines)
    _check(text, changed, setting)
    return changed


def _comment(line: str) -> str:
    """The comment at the end of a setting's line, with the space before it, or nothing."""
    for found in re.finditer(r"\s*#", line):
        try:
            # A # inside a value leaves a line that does not read on its own.
            tomllib.loads(line[: found.start()])
        except tomllib.TOMLDecodeError:
            continue
        return line[found.start() :].rstrip("\n")
    return ""


def _check(before: str, after: str, setting: Setting) -> None:
    """Make sure the new text holds the old settings with only that one changed."""
    expected: dict[str, Any] = tomllib.loads(before)
    tables: list[object] = [expected]
    # A dotted name such as runners.services counts through every table above it.
    for part in setting.table.split("."):
        parents = [cast(dict[str, Any], table) for table in tables]
        # Only a plain table that is missing altogether is added, as above.
        if part == setting.table:
            parents[0].setdefault(part, {})
        below: list[object] = [parent.get(part, []) for parent in parents]
        tables = []
        for found in below:
            tables += cast(list[object], found) if isinstance(found, list) else [found]
    cast(dict[str, Any], tables[setting.number])[setting.key] = setting.value
    if tomllib.loads(after) != expected:
        raise ValueError(f"{setting.key} could not be set without changing other settings.")
