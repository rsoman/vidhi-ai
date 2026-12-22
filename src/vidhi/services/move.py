"""Reads and changes the harness version in a project (the command is vidhi.cli.move)."""

import os
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vidhi.adapters.github_cli import Gh, reason
from vidhi.adapters.processes import run_captured
from vidhi.core.project import SETTINGS_FILE
from vidhi.core.release_notes import VERSION
from vidhi.core.version_places import (
    HARNESS_REPOSITORY,
    Place,
    PlaceError,
    pin_place,
    settings_place,
    with_version,
    workflow_places,
)
from vidhi.services.doctor import check_project

CLAUDE_SETTINGS = Path(".claude") / "settings.json"
WORKFLOWS = Path(".github") / "workflows"
RELEASES = f"repos/{HARNESS_REPOSITORY}/releases?per_page=100"


class MoveError(Exception):
    """The move cannot go ahead; the message says why."""


@dataclass(frozen=True)
class VersionFiles:
    """The project's files that name the version: their bytes today and the places in them."""

    originals: dict[str, bytes]
    places: list[Place]


def released_versions(gh: Gh) -> dict[str, str]:
    """Each released version with its release notes, read from GitHub."""
    result = gh.api("GET", RELEASES)
    if not result.ok:
        raise MoveError(f"Could not read the harness's releases from GitHub: {reason(result)}")
    released: dict[str, str] = {}
    entries: list[dict[str, Any]] = result.data or []
    for entry in entries:
        version = str(entry.get("tag_name", "")).removeprefix("v")
        unpublished = entry.get("draft") or entry.get("prerelease")
        if VERSION.fullmatch(version) and not unpublished:
            released[version] = entry.get("body") or ""
    if not released:
        raise MoveError("GitHub lists no releases of the harness.")
    return released


def read_version_files(root: Path) -> VersionFiles:
    """Every place in the project that names the version.

    Stops at the first file that cannot be read, understood or written, so that a project is
    never left half moved.
    """
    originals: dict[str, bytes] = {}
    places: list[Place] = []
    settings = SETTINGS_FILE.as_posix()
    data, text = _read(root, settings)
    places.append(_find(settings_place, settings, text))
    originals[settings] = data

    pin_file = CLAUDE_SETTINGS.as_posix()
    # The harness's own repository runs its own code, so it has no plugin version to pin.
    own_repository = _repository(text) == HARNESS_REPOSITORY
    if (root / CLAUDE_SETTINGS).exists() or not own_repository:
        data, pin_text = _read(root, pin_file)
        pin = _find(pin_place, pin_file, pin_text)
        if pin is not None:
            places.append(pin)
            originals[pin_file] = data
        elif not own_repository:
            raise MoveError(
                f"{pin_file}: it does not pin the harness's plugin to a version; run harness-init."
            )

    for path in sorted((root / WORKFLOWS).glob("*.y*ml")):
        name = path.relative_to(root).as_posix()
        data, text = _read(root, name)
        found = workflow_places(name, text)
        if found:
            places += found
            originals[name] = data

    for name in originals:
        if not os.access(root / name, os.W_OK):
            raise MoveError(f"{name}: it cannot be written; check the file's permissions.")
    return VersionFiles(originals, places)


def _read(root: Path, name: str) -> tuple[bytes, str]:
    """A file's bytes and its text, with the line endings it has."""
    try:
        data = (root / name).read_bytes()
        return data, data.decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise MoveError(f"{name}: it cannot be read ({error}).") from None


def _find(finder: Callable[[str, str], Any], name: str, text: str) -> Any:
    """What finder finds in the file, with the file named in any error."""
    try:
        return finder(name, text)
    except PlaceError as error:
        raise MoveError(f"{name}: {error}") from None


def _repository(settings_text: str) -> str:
    """The project's repository, from settings that are already known to be valid TOML."""
    return str(tomllib.loads(settings_text).get("project", {}).get("repository", ""))


def write_version(root: Path, files: VersionFiles, version: str) -> list[str]:
    """Write version into every place; return the files changed.

    If one file cannot be written, the files already written are put back.
    """
    changed: dict[str, bytes] = {}
    for name, data in files.originals.items():
        places = [place for place in files.places if place.file == name]
        new = with_version(data.decode("utf-8"), places, version).encode("utf-8")
        if new != data:
            changed[name] = new
    written: list[str] = []
    try:
        for name, new in changed.items():
            written.append(name)
            (root / name).write_bytes(new)
    except OSError as error:
        left = _restore(root, files, written)
        outcome = f"Could not restore: {', '.join(left)}." if left else "Nothing was changed."
        raise MoveError(f"Could not write {written[-1]} ({error}). {outcome}") from None
    return written


def _restore(root: Path, files: VersionFiles, written: list[str]) -> list[str]:
    """Put the old bytes back; return the files that could not be put back."""
    left: list[str] = []
    for name in written:
        try:
            if (root / name).read_bytes() != files.originals[name]:
                (root / name).write_bytes(files.originals[name])
        except OSError:
            left.append(name)
    return left


def health_check(
    root: Path, version: str, *, running: str, rules_dir: Path | None
) -> tuple[int, str]:
    """Run the health check of version on the project; return its exit code and what it says.

    Another version than the one running is checked by that version's own health check.
    """
    if version != running:
        source = f"git+https://github.com/{HARNESS_REPOSITORY}@v{version}"
        return run_captured(["uvx", "--from", source, "harness-doctor"], cwd=root)
    problems = check_project(root, generic_dir=rules_dir, running_version=running)
    if problems:
        return 1, "\n".join(problems)
    return 0, "The health check passed."
