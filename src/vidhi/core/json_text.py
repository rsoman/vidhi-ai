"""Edits to JSON text that keep every byte the author wrote: find a member, insert a new one.

Why not json.loads and json.dumps: re-serialising a settings file the owner wrote would change its
spacing, order and line endings. These helpers scan the text just enough to find where an object
opens and where its members are, then insert new text in the file's own indentation style.
Plain functions on strings: no files, no I/O.
"""

import json
from dataclasses import dataclass
from typing import Any


class JsonTextError(ValueError):
    """The text is not JSON these helpers can scan (a string or bracket never ends)."""


def skip_space(text: str, i: int) -> int:
    """The index of the first non-whitespace character at or after i."""
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    return i


def _skip_string(text: str, i: int) -> int:
    """The index just after the JSON string that starts at i (text[i] is its opening quote).

    A backslash always takes the next character with it, so an escaped quote does not end it.
    """
    j = i + 1
    while j < len(text):
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == '"':
            return j + 1
        j += 1
    raise JsonTextError("a string never ends.")


def _skip_value(text: str, i: int) -> int:
    """The index just after the JSON value that starts at i.

    How: a string is skipped whole; an object or array by counting brackets, skipping strings
    inside so a brace in a string does not count; anything else (number, true, false, null) runs
    to the next comma, closing bracket or whitespace.
    """
    if text[i] == '"':
        return _skip_string(text, i)
    if text[i] in "{[":
        depth = 0
        j = i
        while j < len(text):
            if text[j] == '"':
                j = _skip_string(text, j)
                continue
            if text[j] in "{[":
                depth += 1
            elif text[j] in "}]":
                depth -= 1
                if depth == 0:
                    return j + 1
            j += 1
        raise JsonTextError("a bracket is never closed.")
    j = i
    while j < len(text) and text[j] not in ",}] \t\r\n":
        j += 1
    return j


@dataclass(frozen=True)
class _Member:
    """One member of a JSON object in the text: its key and where the key and value sit."""

    key: str
    key_start: int
    value_start: int
    value_end: int


def _members(text: str, open_index: int) -> tuple[list[_Member], int]:
    """The members of the object whose { is at open_index, and the index of its }.

    The file was already parsed, so its shape is valid; this only finds where things are.
    """
    members: list[_Member] = []
    i = skip_space(text, open_index + 1)
    while text[i] != "}":
        key_end = _skip_string(text, i)
        key: str = json.loads(text[i:key_end])
        value_start = skip_space(text, skip_space(text, key_end) + 1)  # past the colon
        value_end = _skip_value(text, value_start)
        members.append(_Member(key, i, value_start, value_end))
        i = skip_space(text, value_end)
        if text[i] == ",":
            i = skip_space(text, i + 1)
    return members, i


def member_value_start(text: str, key: str) -> int:
    """Where the value of the top-level member key starts. With a repeated key the last one
    counts, as it does for json.loads."""
    members, _ = _members(text, skip_space(text, 0))
    return [member for member in members if member.key == key][-1].value_start


def value_span(text: str, keys: tuple[str, ...]) -> tuple[int, int]:
    """Where the value reached by following keys through nested objects starts and ends."""
    start, end = skip_space(text, 0), len(text)
    for key in keys:
        members, _ = _members(text, start)
        member = [member for member in members if member.key == key][-1]
        start, end = member.value_start, member.value_end
    return start, end


def _line_indent(text: str, index: int) -> str:
    """The whitespace at the start of the line that holds index."""
    start = text.rfind("\n", 0, index) + 1
    end = start
    while end < len(text) and text[end] in " \t":
        end += 1
    return text[start:end]


def _indent_unit(text: str) -> str:
    """One level of the file's indent: a tab if its lines are indented with tabs, else the
    smallest number of leading spaces on any line, else two spaces."""
    widths: list[int] = []
    for line in text.splitlines():
        if line.startswith("\t"):
            return "\t"
        stripped = line.lstrip(" ")
        if stripped and len(stripped) < len(line):
            widths.append(len(line) - len(stripped))
    return " " * min(widths) if widths else "  "


def insert_member(text: str, open_index: int, key: str, value: Any) -> str:
    """text with `"key": value` added as the last member of the object whose { is at open_index.

    How: the layout follows the object's own. A multi-line object (or an empty one in a
    multi-line file) gets the member on a new line at its members' indent, in the file's line
    ending, with the value indented to match; a one-line object gets `, "key": value` on the
    same line. Nothing already in the text moves or changes.
    """
    members, close = _members(text, open_index)
    newline = "\r\n" if "\r\n" in text else "\n"
    unit = _indent_unit(text)
    multiline = "\n" in text[open_index:close] or (not members and "\n" in text)
    pair = f"{json.dumps(key)}: "
    if not multiline:
        rendered = pair + json.dumps(value)
        if members:
            at = members[-1].value_end
            return text[:at] + ", " + rendered + text[at:]
        return text[: open_index + 1] + rendered + text[open_index + 1 :]
    if members:
        indent = _line_indent(text, members[-1].key_start)
    else:
        indent = _line_indent(text, open_index) + unit
    body = json.dumps(value, indent=unit).replace("\n", newline + indent)
    rendered = indent + pair + body
    if members:
        at = members[-1].value_end
        return text[:at] + "," + newline + rendered + text[at:]
    outer = _line_indent(text, open_index)
    at = open_index + 1
    return text[:at] + newline + rendered + newline + outer + text[at:]
