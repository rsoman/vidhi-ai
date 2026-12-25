"""Keeps an installed copy of the code as it was, between one test file and the next.

Copying the folder again for every file would give each file new times on disk, and some tools
then build the project again, which needs the network a test does not have. So the folder is
copied again only when a test changed something that was there."""

import os
import shutil
import stat
from contextlib import suppress
from pathlib import Path


class Pristine:
    """An installed folder and the means to put it back as it was."""

    def __init__(self, folder: Path, spare: Path):
        """Keep a spare copy in an empty folder and note how the folder looks now."""
        self._folder, self._spare = folder, spare
        _copy(folder, spare)
        self._before = _entries(folder)

    def restore(self) -> bool:
        """Undo what was done to the folder since. Says whether it had to be copied again."""
        now = _entries(self._folder)
        if any(now.get(path) != state for path, state in self._before.items()):
            remove(self._folder)
            self._folder.mkdir()
            _copy(self._spare, self._folder)
            return True
        # Only new things were added. The longest paths go first, so folders are empty in time.
        for path in sorted(now.keys() - self._before.keys(), key=len, reverse=True):
            entry = self._folder / path
            entry.rmdir() if stat.S_ISDIR(now[path][0]) else entry.unlink()
        return False

    def note(self) -> None:
        """Note how the folder looks now, after it was copied again."""
        self._before = _entries(self._folder)


def remove(folder: Path) -> None:
    """Remove a folder, also when an install or a test took away the right to change parts of it."""
    for path, _, _ in os.walk(folder):
        with suppress(OSError):
            os.chmod(path, stat.S_IRWXU)
    shutil.rmtree(folder, ignore_errors=True)


def _copy(source: Path, target: Path) -> None:
    """Copy a folder, with its links as links."""
    shutil.copytree(source, target, symlinks=True, ignore=_special_files, dirs_exist_ok=True)


def _entries(folder: Path) -> dict[str, tuple[int, ...]]:
    """Everything in the folder with what would change if it were written to. A program without
    administrator rights cannot set the last of these times back."""
    found: dict[str, tuple[int, ...]] = {}
    for path, folders, files in os.walk(folder):
        for name in (*folders, *files):
            entry = os.path.join(path, name)
            info = os.lstat(entry)
            # A folder's times change when anything is added to it, so only its rights count.
            times = () if stat.S_ISDIR(info.st_mode) else (info.st_size, info.st_ctime_ns)
            found[os.path.relpath(entry, folder)] = (info.st_mode, *times)
    return found


def _special_files(folder: str, names: list[str]) -> list[str]:
    """The pipes, sockets and devices in a folder, which cannot be copied."""
    kinds = (stat.S_ISREG, stat.S_ISDIR, stat.S_ISLNK)
    modes = {name: os.lstat(os.path.join(folder, name)).st_mode for name in names}
    return [name for name, mode in modes.items() if not any(kind(mode) for kind in kinds)]
