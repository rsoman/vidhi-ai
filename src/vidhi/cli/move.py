"""`harness-move`: moves a project to another harness version.

Run from the project folder with the version wanted, without installing anything first:

    uvx --from git+https://github.com/rsoman/vidhi-ai@vX.Y.Z harness-move

It changes every place that names the version, together, after showing each change and what the
release notes ask of the project. It writes only when the owner says yes.
"""

import argparse
import sys
from collections.abc import Callable, Mapping
from functools import partial
from pathlib import Path
from typing import TextIO

from vidhi.adapters.github_cli import Gh, GhCli
from vidhi.config.env import environment, generic_dir
from vidhi.core.project import SETTINGS_FILE
from vidhi.core.release_notes import VERSION, between, must_do, numbers
from vidhi.core.run_record import vidhi_version
from vidhi.services.move import (
    MoveError,
    VersionFiles,
    health_check,
    read_version_files,
    released_versions,
    write_version,
)
from vidhi.services.setup_files import git_toplevel

HealthCheck = Callable[[Path, str], tuple[int, str]]
NEXT_STEPS = """
Next:
1. Do what the release notes above ask, then open one PR with these changes.
2. Move every project on this computer to the same version: they all share one plugin.
3. On this computer, set the VIDHI_VERSION variable to {version}, open a new terminal and
   restart Claude Code in the project. If it still loads the old version, run
   /plugin marketplace update vidhi.
"""


# Exempt from the argument limit: every outside dependency (folder, terminal, gh, environment,
# health check) is passed in so that tests can run the whole command; all are named.
def run(  # noqa: PLR0913
    argv: list[str],
    *,
    cwd: Path,
    out: TextIO,
    ask: Callable[[str], str],
    gh: Gh,
    environ: Mapping[str, str],
    running: str,
    health_check: HealthCheck,
) -> int:
    """Move the project. Exit 0 done, declined or nothing to do, 1 the health check or a write
    failed, 2 refused before writing."""
    parser = argparse.ArgumentParser(
        prog="harness-move",
        description="Move this project to another version of the harness.",
    )
    parser.add_argument("version", nargs="?", help=f"X.Y.Z (default: {running}, this command's)")
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return int(stop.code or 0)
    if environ.get("HARNESS_ROLE"):
        out.write("harness-move does not run inside a team run (HARNESS_ROLE is set).\n")
        return 2
    root = git_toplevel(cwd) or cwd
    if not (root / SETTINGS_FILE).is_file():
        out.write(
            f"This is not a project on the harness: there is no {SETTINGS_FILE.as_posix()}. "
            "Run harness-init to set it up.\n"
        )
        return 2
    target = (args.version or running).removeprefix("v")
    try:
        released = released_versions(gh)
        _check_released(target, released)
        files = read_version_files(root)
    except MoveError as error:
        out.write(f"{error}\nNothing written.\n")
        return 2
    if all(place.found == place.wanted(target) for place in files.places):
        out.write(f"This project already uses vidhi {target} everywhere. Nothing to change.\n")
        return 0
    _show_changes(out, files, target)
    _show_notes(out, released, files, target)
    if ask("Change these files? [y/N]: ").strip().lower() not in ("y", "yes"):
        out.write("Nothing written.\n")
        return 0
    try:
        written = write_version(root, files, target)
    except MoveError as error:
        out.write(f"{error}\n")
        return 1
    out.write(f"Changed {len(written)} files.\n\nHealth check:\n")
    code, report = health_check(root, target)
    out.write(f"{report}\n")
    out.write(NEXT_STEPS.format(version=target))
    return 1 if code else 0


def _check_released(target: str, released: dict[str, str]) -> None:
    """Stop unless target is a released version."""
    if target not in released:
        latest = max(released, key=numbers)
        raise MoveError(
            f"'{target}' is not a released version of vidhi; the latest released version is "
            f"{latest}."
        )


def _versions_found(files: VersionFiles) -> list[str]:
    """Each different version the project names today."""
    return sorted({place.found.removeprefix("v") for place in files.places})


def _show_changes(out: TextIO, files: VersionFiles, target: str) -> None:
    """Show today's version and every change."""
    found = _versions_found(files)
    if len(found) > 1:
        out.write(f"The project names different versions today: {', '.join(found)}.\n")
    else:
        out.write(f"Today: {found[0]}\n")
    out.write(f"Moving to: {target}\n\nChanges:\n")
    for place in files.places:
        new = place.wanted(target)
        change = f"{place.found} -> {new}" if place.found != new else f"{new} (no change)"
        out.write(f"  {place.file}, line {place.line}: {change}\n")


def _show_notes(out: TextIO, released: dict[str, str], files: VersionFiles, target: str) -> None:
    """Show what the releases between today's versions and target ask of a project."""
    found = _versions_found(files)
    older = any(VERSION.fullmatch(v) and numbers(v) > numbers(target) for v in found)
    if older:
        out.write(
            f"\n{target} is older than what the project uses today. You lose what the "
            "releases below added, and may need to undo what they asked for.\n"
        )
    for version in between(list(released), found, target):
        out.write(f"\nRelease notes of {version}:\n{must_do(released[version])}\n")
    out.write("\n")


def main() -> None:
    """The `harness-move` entry point: wire in the real terminal, gh and environment."""
    running = vidhi_version()
    check = partial(health_check, running=running, rules_dir=generic_dir())
    try:
        code = run(
            sys.argv[1:],
            cwd=Path.cwd(),
            out=sys.stdout,
            ask=input,
            gh=GhCli(),
            environ=environment(),
            running=running,
            health_check=check,
        )
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.", file=sys.stderr)
        code = 2
    sys.exit(code)


if __name__ == "__main__":
    main()
