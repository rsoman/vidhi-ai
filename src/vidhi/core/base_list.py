"""The base list: things no team run may ever do, whatever its role's rules say.

Two places refuse them: the guard, which says why, and Claude Code itself, through deny rules it
gets with every team run. So the list still holds if the guard misses a call.
"""

from pathlib import Path, PurePosixPath

NETWORK_TOOLS = ("curl", "wget", "nc", "ssh", "scp")
OTHER_USER_TOOLS = ("sudo", "su")
PROTECTED_FOLDERS = (".harness", ".github", ".claude")
PROTECTED_FILE = "CLAUDE.md"
SETTINGS_FILE = Path(__file__).with_name("team_settings.json")
REASON = "The base list refuses this in every team run: {what}."


def team_settings() -> str:
    """The settings file every team run gives Claude Code: the base list as deny rules.

    A file, not JSON on the command line, because Windows can mangle quotes in arguments.
    """
    return str(SETTINGS_FILE)


def deny_rules() -> list[str]:
    """The base list written as Claude Code deny rules."""
    programs = [f"Bash({name} *)" for name in (*NETWORK_TOOLS, *OTHER_USER_TOOLS)]
    folders = [f"Edit({folder}/**)" for folder in PROTECTED_FOLDERS]
    return [*programs, *folders, f"Edit({PROTECTED_FILE})", "Edit(**/.env*)"]


def program_refusal(names: list[str]) -> str | None:
    """Why the base list refuses a command that runs one of these programs, or None."""
    for name in names:
        program = PurePosixPath(name).name
        if program in NETWORK_TOOLS:
            return REASON.format(
                what=f"`{program}` (only the GitHub command `gh` may use the network)"
            )
        if program in OTHER_USER_TOOLS:
            return REASON.format(what=f"`{program}` (no command runs as another user)")
    return None


def path_refusal(relative: str) -> str | None:
    """Why the base list refuses a change to this file (a path inside the project), or None."""
    path = PurePosixPath(relative)
    in_folder = bool(path.parts) and path.parts[0] in PROTECTED_FOLDERS
    if in_folder or relative == PROTECTED_FILE or path.name.startswith(".env"):
        return REASON.format(what=f"changing {relative} (a harness or secret file)")
    return None
