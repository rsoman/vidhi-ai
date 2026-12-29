"""Where a team's file tools may go while its commands run in a container.

The commands of the team can put a link anywhere they can write, so a path is judged by where it
ends, followed link by link.
"""

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# The tools that change one file, the tools that read one file, and the tools that search.
CHANGES = {
    "Write": "file_path",
    "Edit": "file_path",
    "MultiEdit": "file_path",
    "NotebookEdit": "notebook_path",
}
READS = {"Read": "file_path", "NotebookRead": "notebook_path"}
# Each search tool, with the field that holds its file name pattern.
SEARCHES = {"Glob": "pattern", "Grep": "glob"}
FILE_TOOLS = frozenset({*CHANGES, *READS, *SEARCHES})
# The tools that touch no file of this machine by themselves. Their commands run in the container.
OTHER_TOOLS = frozenset(
    {"Bash", "Monitor", "Skill", "Agent", "Task", "TaskStop", "TodoWrite", "ToolSearch"}
)
# Links of the system itself: what they point to depends on which program asks.
SYSTEM_FOLDER = Path("/proc")
LINKS = 40
# The mark some programs put at the start of a text. It does not show, and tools trim it.
UNSEEN = "\ufeff"
BRACES = re.compile(r"\{([^{}]*,[^{}]*)\}")
MOST_PATTERNS = 64


@dataclass(frozen=True)
class Places:
    """The folders and files of one step that file tools may use."""

    clone: Path
    temp: Path
    read_only: tuple[Path, ...] = ()
    # Files the harness waits for, such as an interview draft. They may only be written.
    returned: tuple[Path, ...] = ()


def reach_refusal(tool: str, given: dict[str, Any], places: Places, cwd: Path) -> str | None:
    """Why this tool call is refused, or None. cwd is the folder Claude Code is in."""
    if tool in OTHER_TOOLS:
        return _way_out(tool, given)
    if tool not in FILE_TOOLS:
        return f"The tool {tool} is not one a team may use while its commands run in a container."
    if tool in SEARCHES:
        pattern = given.get(SEARCHES[tool])
        if pattern is not None and _leaves_its_folder(pattern):
            return f"The search pattern {pattern} may look outside its folder."
        path = given.get("path") or str(cwd)
    else:
        path = given.get(CHANGES.get(tool) or READS[tool])
    if isinstance(path, str) and path and _allowed(path, tool in CHANGES, places, cwd):
        return None
    return f"{tool} may not use {path}: a file tool stays in the step's own folders."


def places_of(path: str, cwd: Path) -> list[Path]:
    """Every place a tool could end at for this path: it may drop `..` before it follows links or
    after. Empty when the path cannot be followed, or a tool could read it as another path: tools
    trim unseen characters and read ~ in their own way."""
    if path.startswith("~") or path != path.strip().strip(UNSEEN).strip():
        return []
    full = os.path.join(cwd, path)
    ends: list[Path] = []
    for way in {full, os.path.normpath(full)}:
        end = _follow(way)
        if end is None:
            return []
        ends.append(end)
    return ends


def _way_out(tool: str, given: dict[str, Any]) -> str | None:
    """Why a tool that uses no file path is still refused, or None."""
    if tool == "Monitor" and "ws" in given:
        return "A team may not watch a network address."
    if tool in ("Agent", "Task") and given.get("isolation"):
        return "A helper may not be given its own copy of the project."
    return None


def _allowed(path: str, changes: bool, places: Places, cwd: Path) -> bool:
    """Whether every place the path could end at is one the tool may use."""
    ends = places_of(path, cwd)
    return bool(ends) and all(_may_use(end, changes, places) for end in ends)


def _may_use(end: Path, changes: bool, places: Places) -> bool:
    """Whether a tool may read, or change, what is at this place."""
    folders = [places.clone, places.temp]
    if changes:
        if end in [_real(file) for file in places.returned]:
            return True
    else:
        folders += places.read_only
    return any(end.is_relative_to(_real(folder)) for folder in folders)


def _real(path: Path) -> Path:
    """Where one of the harness's own folders really is."""
    return Path(os.path.realpath(path))


def _follow(path: str) -> Path | None:
    """Where an absolute path ends, one link at a time. None when it goes through the system's
    process folder, has too many links or cannot be read."""
    end = Path("/")
    parts = path.split("/")
    links = 0
    try:
        while parts:
            part = parts.pop(0)
            if part in ("", "."):
                continue
            if part == "..":
                end = end.parent
                continue
            step = end / part
            if step.is_relative_to(SYSTEM_FOLDER):
                return None
            if not step.is_symlink():
                end = step
                continue
            links += 1
            if links > LINKS:
                return None
            target = os.readlink(step)
            if target.startswith("/"):
                end = Path("/")
            parts = target.split("/") + parts
        os.stat(end)
    except FileNotFoundError:
        return end
    except (OSError, ValueError):
        return None
    return end


def _leaves_its_folder(pattern: object) -> bool:
    """Whether a file name pattern could name something outside the folder that is searched."""
    if not isinstance(pattern, str):
        return True
    patterns = _spelled_out(pattern.replace("\\", "").replace(UNSEEN, ""))
    if patterns is None:
        return True
    words = [word for one in patterns for word in re.split(r"[\s,]+", one)]
    return any(word.startswith(("/", "~")) or ".." in re.sub("[{}]", "", word) for word in words)


def _spelled_out(pattern: str) -> list[str] | None:
    """The pattern with each {a,b} written out, or None when that gives too many to check."""
    patterns = [pattern]
    while any(BRACES.search(one) for one in patterns):
        written: list[str] = []
        for one in patterns:
            found = BRACES.search(one)
            if found is None:
                written.append(one)
                continue
            start, end = found.span()
            written += [one[:start] + choice + one[end:] for choice in found[1].split(",")]
        if len(written) > MOST_PATTERNS:
            return None
        patterns = written
    return patterns
