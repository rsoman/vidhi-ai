"""Keeps source files short enough to read.

Every Python file under `src/` must stay at or under the line limit in `pyproject.toml`
(`[tool.vidhi.file-size]`), unless it is listed there with a reason. The list may only shrink: a
listed file that no longer exists, or is back under the limit, fails too, so the stale entry is
removed in the same change that made it stale.
"""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _settings() -> tuple[int, dict[str, str]]:
    """Read the line limit and the listed exceptions (path to reason) from pyproject.toml."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    section = data["tool"]["vidhi"]["file-size"]
    return section["limit"], section.get("allowed", {})


def _line_counts() -> dict[str, int]:
    """Count the lines of every Python file under src/, keyed by its path from the repo root."""
    counts: dict[str, int] = {}
    for path in sorted((ROOT / "src").rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        counts[path.relative_to(ROOT).as_posix()] = len(text.splitlines())
    return counts


def test_long_files_are_listed_with_a_reason() -> None:
    """A file over the limit must be listed, and its reason must say something."""
    limit, allowed = _settings()
    too_long = {
        path: lines
        for path, lines in _line_counts().items()
        if lines > limit and path not in allowed
    }
    assert too_long == {}, f"over {limit} lines and not listed in pyproject.toml: {too_long}"
    empty_reasons = [path for path, reason in allowed.items() if not reason.strip()]
    assert empty_reasons == []


def test_listed_files_are_still_long() -> None:
    """A listed file that is gone or back under the limit must leave the list."""
    limit, allowed = _settings()
    counts = _line_counts()
    stale = [path for path in allowed if counts.get(path, 0) <= limit]
    assert stale == [], f"remove from [tool.vidhi.file-size.allowed]: {stale}"
