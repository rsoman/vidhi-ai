"""The part of the project settings that says where the design system is."""

from pathlib import PurePosixPath, PureWindowsPath
from typing import cast


class DesignSystemError(Exception):
    """The [design] settings are invalid. The message names the setting and the bad value."""


def read_design_system(value: object) -> tuple[str, ...]:
    """The design system paths from the settings. Each must stay inside the repository, because the
    designer may write to it.
    """
    where = "[design] system"
    if not isinstance(value, dict):
        raise DesignSystemError("[design] must be a table.")
    paths: object = cast(dict[str, object], value).get("system", [])
    if not isinstance(paths, list) or not all(
        isinstance(p, str) for p in cast(list[object], paths)
    ):
        raise DesignSystemError(f"{where} must be a list of paths.")
    result = tuple(cast(list[str], paths))
    for path in result:
        parts = PurePosixPath(path.replace("\\", "/")).parts
        outside = (
            not path.strip()
            or PurePosixPath(path).is_absolute()
            or PureWindowsPath(path).is_absolute()
            or PureWindowsPath(path).drive != ""
            or ".." in parts
        )
        if outside:
            raise DesignSystemError(f"{where} has '{path}': use a path inside the repository.")
    return result
