"""Path patterns from the project settings.

An entry ending in "/" is a folder and matches everything below it. Any other entry is a glob
matched against the whole path from the repository root ("*" also crosses "/").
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
