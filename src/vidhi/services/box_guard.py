"""The guard's part in a step whose commands run in a container.

The harness writes a description of the container into a folder the team cannot see and names that
folder to the hook. The hook then freezes the container before a file tool is checked, and releases
it when the tool is done. When anything about the container fails, no later call passes.
"""

import json
import os
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.freeze import Freeze
from vidhi.core.door_rules import plain
from vidhi.core.file_reach import FILE_TOOLS, Places, places_of, reach_refusal

# Names the folder with the container's description. Not set: the step has no container.
BOX_VARIABLE = "VIDHI_BOX"
BOX_FILE = "box.json"
# Left when the step's container can no longer be used. It may hold the reason for the record.
BROKEN_FILE = "broken"
GONE = "The container could no longer be used, so the step stopped."
GUARD_STOPPED = "The guard stopped working, so the step stopped."
# Each refused path, for the step's record.
REFUSED_FILE = "refused"
# How many refused paths the record gets, and how much of the end of each.
PATHS_KEPT = 50
PATH_END = 100
BROKEN = "The team's container cannot be frozen or released, so the step is over."
PLAIN_NAME = re.compile(r"[\w-]+")
PATH_KEYS = ("file_path", "notebook_path", "path")
# Gives the role's reason to refuse a call with these inputs, or None.
Rules = Callable[[dict[str, Any]], str | None]


@dataclass(frozen=True)
class BoxSettings:
    """A step's container and the folders around it."""

    name: str
    clone: Path
    temp: Path
    # Claude Code's own temporary folder, where it saves the output of long commands.
    claude_temp: Path
    read_only: tuple[Path, ...] = ()
    returned: tuple[Path, ...] = ()
    # The settings the team's commands have, none of them secret.
    env: tuple[tuple[str, str], ...] = ()
    # The Python inside the container.
    python: str = "python3"


def save_box(folder: Path, box: BoxSettings) -> None:
    """Write the description of a step's container."""
    text = json.dumps(asdict(box), default=str)
    (folder / BOX_FILE).write_text(text, encoding="utf-8")


def writable_places(folder: Path) -> tuple[Path, ...]:
    """The step's temporary folder and the files the harness waits for. None when the
    description cannot be read, which check_call then reports."""
    try:
        box = load_box(folder)
    except Exception:  # check_call ends the step for this
        return ()
    return (box.temp, *box.returned)


def check_call(folder: Path, event: dict[str, Any], rules: Rules) -> str | None:
    """Why a call is refused, or None. A file tool that passes leaves the container frozen."""
    if (folder / BROKEN_FILE).exists():
        return BROKEN
    try:
        box = load_box(folder)
    except Exception:  # without the description, nothing can be checked or released
        return _break(folder)
    tool, given = event["tool_name"], event.get("tool_input", {})
    cwd = Path(event.get("cwd") or box.clone)
    if tool not in FILE_TOOLS:
        return reach_refusal(tool, given, _places(box, event), cwd) or rules(given)
    call = event.get("tool_use_id")
    if not isinstance(call, str) or not call:
        return "The call has no id, so it cannot be followed."
    freeze = Freeze(folder, box.name)
    try:
        frozen = freeze.hold(call)
    except Exception:  # whatever went wrong, it is not known to be frozen
        return _break(folder)
    if not frozen:
        return _break(folder)
    refusal = f"{tool} could not be checked."
    try:
        refusal = (
            reach_refusal(tool, given, _places(box, event), cwd)
            or rules(given)
            or _rules_at_the_end(given, cwd, rules)
        )
    finally:
        # Nothing follows a refused call, so it lets go here, also when the check itself failed.
        if refusal is not None:
            _release(folder, freeze, [call])
            _note(folder, given)
    return refusal


def call_ended(folder: Path, event: dict[str, Any]) -> None:
    """Release what one call, or one batch of calls, held."""
    batch = cast(list[dict[str, Any]], event.get("tool_calls") or [event])
    calls = [str(each.get("tool_use_id")) for each in batch]
    try:
        name = load_box(folder).name
    except Exception:  # without the description, nothing can be released
        _break(folder)
        return
    _release(folder, Freeze(folder, name), calls)


def _release(folder: Path, freeze: Freeze, calls: list[str]) -> None:
    """Let go for these calls, and end the step when that fails."""
    try:
        released = freeze.release(calls)
    except Exception:  # whatever went wrong, it may still be frozen
        released = False
    if not released:
        _break(folder)


def load_box(folder: Path) -> BoxSettings:
    """Read the container's description. Anything missing or odd raises, which refuses the call."""
    found = json.loads((folder / BOX_FILE).read_text(encoding="utf-8"))
    return BoxSettings(
        name=found["name"],
        clone=Path(found["clone"]),
        temp=Path(found["temp"]),
        claude_temp=Path(found["claude_temp"]),
        read_only=tuple(map(Path, found["read_only"])),
        returned=tuple(map(Path, found["returned"])),
        env=tuple((name, value) for name, value in found["env"]),
        python=found["python"],
    )


def _places(box: BoxSettings, event: dict[str, Any]) -> Places:
    """The places of the step, with the saved output of the session that is asking."""
    saved: tuple[Path, ...] = ()
    session, record = event.get("session_id"), event.get("transcript_path")
    if isinstance(session, str) and PLAIN_NAME.fullmatch(session) and isinstance(record, str):
        project = Path(record).parent
        user = os.getuid() if hasattr(os, "getuid") else 0
        tasks = box.claude_temp / f"claude-{user}" / project.name / session / "tasks"
        saved = (project / session / "tool-results", tasks)
    return Places(box.clone, box.temp, (*box.read_only, *saved), box.returned)


def _rules_at_the_end(given: dict[str, Any], cwd: Path, rules: Rules) -> str | None:
    """Ask the role's rules again about where each path ends, so a link cannot rename a file."""
    for key in PATH_KEYS:
        path = given.get(key)
        if isinstance(path, str) and path:
            for end in places_of(path, cwd):
                refusal = rules({**given, key: str(end)})
                if refusal:
                    return refusal
    return None


def _note(folder: Path, given: dict[str, Any]) -> None:
    """Keep the path of a refused call for the step's record."""
    path = next((str(given[key]) for key in PATH_KEYS if given.get(key)), None)
    if path:
        with (folder / REFUSED_FILE).open("a", encoding="utf-8") as file:
            file.write(json.dumps(path) + "\n")


def refused_paths(folder: Path) -> tuple[str, ...]:
    """The paths the guard refused, each once, made safe to show."""
    try:
        lines = (folder / REFUSED_FILE).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return ()
    paths = dict.fromkeys(plain(str(json.loads(line))[-PATH_END:]) for line in lines)
    return tuple(f"Refused file: {path}." for path in list(paths)[:PATHS_KEPT])


def guard_failed(folder: Path) -> None:
    """End the step after the guard itself failed, so that no later call passes."""
    _break(folder)


def _break(folder: Path) -> str:
    """Mark the container as unusable, because the guard could not do its work."""
    (folder / BROKEN_FILE).write_text(GUARD_STOPPED, encoding="utf-8")
    return BROKEN
