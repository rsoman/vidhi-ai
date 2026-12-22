"""Matches file paths against the patterns in the project settings. A pattern ending in "/" covers a
whole folder.
"""

from fnmatch import fnmatchcase


def matches(relative_path: str, patterns: tuple[str, ...]) -> str | None:
    """Return the first pattern that matches the path, or None."""
    for pattern in patterns:
        if pattern.endswith("/"):
            if relative_path.startswith(pattern) or relative_path == pattern.rstrip("/"):
                return pattern
        elif fnmatchcase(relative_path, pattern):
            return pattern
    return None
