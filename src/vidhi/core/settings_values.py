"""Reads single values out of the project settings, with a clear message when one is wrong."""

import re
from typing import Any

from vidhi.core.settings_file import SETTINGS_FILE

# An image name, with or without its digest. Nothing that docker could read as an option or
# that could start a new line in a log.
IMAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:-]*(@sha256:[0-9a-f]{64})?")


class ProjectConfigError(Exception):
    """The project's settings are missing or invalid."""


def required_text(table: dict[str, Any], key: str) -> str:
    """A required non-empty string value, or ProjectConfigError naming the key."""
    value = table.get(key)
    if not isinstance(value, str) or not value:
        raise ProjectConfigError(f"{key} must be a non-empty string in {SETTINGS_FILE.as_posix()}.")
    return value


def optional_text(table: dict[str, Any], key: str) -> str:
    """A text setting that may be left out."""
    value: object = table.get(key, "")
    if not isinstance(value, str):
        raise ProjectConfigError(f"{key} must be a string in {SETTINGS_FILE.as_posix()}.")
    return value


def image_name(table: dict[str, Any]) -> str:
    """A container image name that may be left out."""
    image = optional_text(table, "image")
    if image and not IMAGE_NAME.fullmatch(image):
        raise ProjectConfigError(f"image must be an image name in {SETTINGS_FILE.as_posix()}.")
    return image


def text_list(table: dict[str, Any], key: str) -> tuple[str, ...]:
    """An optional list of text settings, or an error naming the setting."""
    value: object = table.get(key, [])
    items: list[str] = []
    if isinstance(value, list):
        # The else below the loop runs only when every item was text.
        for item in value:  # pyright: ignore[reportUnknownVariableType]
            if not isinstance(item, str):
                break
            items.append(item)
        else:
            return tuple(items)
    raise ProjectConfigError(f"{key} must be a list of strings in {SETTINGS_FILE.as_posix()}.")
