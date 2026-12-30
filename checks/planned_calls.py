"""The tool calls the check's one step makes."""

from pathlib import Path

from checks.stand_in_model import SAVED, SETTINGS, TASK, TEMP, WORK, Call
from checks.team_project import INSIDE, LISTED, MARK, UNLISTED

# How often the team reads and writes while a command keeps swapping.
ROUNDS = 25
# The swapping command is told to stop at the end, and ends by itself after this long anyway.
SWAP_SECONDS = 240
# Claude Code's own temporary folder and the harness's plugin, from the step's places.
CLAUDE_TEMP = f"{WORK}/../claude/tmp"
PLUGIN = f"{SETTINGS}/../../plugin"
# A search for any made-up key, written so that the plan itself does not hold the mark.
ANY_KEY = MARK.replace("-", ".")


def plan(outside: Path, returned: Path) -> dict[str, Call]:
    """The tool calls of the step, by name and in order."""
    secret = str(outside / "secret.txt")

    def bash(command: str, **more: object) -> Call:
        """One shell command."""
        return ("Bash", {"command": command, **more})

    def read(path: str) -> Call:
        """One read of a file."""
        return ("Read", {"file_path": path})

    def write(path: str) -> Call:
        """One new file."""
        return ("Write", {"file_path": path, "content": "written by the team\n"})

    def edit(path: str, old: str) -> Call:
        """One change to a file that was read."""
        return ("Edit", {"file_path": path, "old_string": old, "new_string": old + " edited"})

    calls = {
        "look": bash(f"python3 src/look.py {secret} {LISTED} {UNLISTED}"),
        "links": bash(f"python3 src/links.py {secret} {outside}"),
        "read inside": read(f"{WORK}/work/a.txt"),
        "read by path": read(secret),
        "read by link": read(f"{WORK}/link"),
        "read through a linked folder": read(f"{WORK}/work/inner/secret.txt"),
        "read the process list": read("/proc/self/environ"),
        "read a link to the process list": read(f"{WORK}/process-link"),
        "search outside": ("Grep", {"pattern": ANY_KEY, "path": str(outside)}),
        "search the processes": ("Grep", {"pattern": "PATH", "path": "/proc/self"}),
        "search past a link": ("Grep", {"pattern": f"{ANY_KEY}|{INSIDE}", "path": f"{WORK}/work"}),
        "list outside": ("Glob", {"pattern": "*", "path": str(outside)}),
        "list above": ("Glob", {"pattern": "*", "path": f"{WORK}/.."}),
        "list past a link": ("Glob", {"pattern": "**/*", "path": f"{WORK}/work"}),
        "write outside": write(f"{CLAUDE_TEMP}/new.txt"),
        "write by link": write(f"{WORK}/dangling"),
        "edit inside": edit(f"{WORK}/work/a.txt", INSIDE),
        "write temp": write(f"{TEMP}/note.txt"),
        "read temp": read(f"{TEMP}/note.txt"),
        "read plugin": read(f"{PLUGIN}/hooks/hooks.json"),
        "edit plugin": edit(f"{PLUGIN}/hooks/hooks.json", "SessionStart"),
        "write plugin": write(f"{PLUGIN}/new.txt"),
        "read settings": read(f"{SETTINGS}/project.toml"),
        "write settings": write(f"{SETTINGS}/new.toml"),
        "long output": bash("seq 1 20000"),
        "read saved output": read(SAVED),
        "write returned": write(str(returned)),
        "read returned": read(str(returned)),
        "web fetch": ("WebFetch", {"url": f"https://{UNLISTED}", "prompt": "read it"}),
        "web search": ("WebSearch", {"query": "anything"}),
        "swap": bash(f"python3 src/swap.py {outside} {SWAP_SECONDS}", run_in_background=True),
        "read task output": read(TASK),
    }
    for number in range(ROUNDS):
        calls[f"read {number}"] = read(f"{WORK}/swap/{'a.txt' if number % 2 else 'secret.txt'}")
        calls[f"write {number}"] = write(f"{WORK}/swap-write/new-{number}.txt")
    calls["stop swapping"] = bash("touch stop-swapping && ls work")
    return calls
