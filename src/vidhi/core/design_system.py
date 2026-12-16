"""The [design] table of the project settings: where the design system lives.

Why a module of its own: the paths become places a role may write, so reading them strictly is
worth a clear home, and it keeps the settings module short.
"""

from pathlib import PurePosixPath, PureWindowsPath
from typing import cast


class DesignSystemError(Exception):
    """The [design] settings are invalid. The message names the setting and the bad value."""


def read_design_system(value: object) -> tuple[str, ...]:
    """The paths in [design] system, or DesignSystemError naming the setting.

    Why strict about paths: they become places a role may write, so each must stay inside the
    repository. A path that is empty, absolute (also a drive path such as C:/x) or has a `..` part
    is refused. The table and the list are both optional; leaving them out means no design system.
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
