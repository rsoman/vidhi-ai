"""The installed folder is put back as it was before the next test file runs."""

import shutil
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from vidhi.services.pristine import Pristine

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="containers run on Linux only")


def _folder(tmp_path: Path) -> tuple[Path, Pristine]:
    """An installed folder with a source file and a package, and its keeper."""
    folder, spare = tmp_path / "code", tmp_path / "spare"
    (folder / "pkg").mkdir(parents=True)
    spare.mkdir()
    (folder / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    (folder / "pkg" / "lib.py").write_text("x\n", encoding="utf-8")
    return folder, Pristine(folder, spare)


def _snapshot(folder: Path) -> dict[str, str]:
    """Every entry of the folder and what it holds."""
    return {
        path.relative_to(folder).as_posix(): path.read_text() if path.is_file() else ""
        for path in folder.rglob("*")
    }


def _replace_folder_with_link(folder: Path, outside: Path) -> None:
    """Put a link to a folder outside where a folder was."""
    shutil.rmtree(folder / "pkg")
    (folder / "pkg").symlink_to(outside)


@pytest.mark.spec063_AC3
@pytest.mark.parametrize(
    "change",
    [
        lambda folder, outside: (folder / "app.py").write_text("VALUE = 2\n"),
        lambda folder, outside: (folder / "app.py").unlink(),
        lambda folder, outside: (folder / "app.py").chmod(0o000),
        lambda folder, outside: (folder / "pkg").chmod(0o000),
        _replace_folder_with_link,
    ],
    ids=["written", "removed", "locked file", "locked folder", "link for a folder"],
)
def test_what_a_test_changed_is_undone(
    tmp_path: Path, change: Callable[[Path, Path], object]
) -> None:
    """The next file sees the folder as installed, and nothing outside it is touched."""
    folder, kept = _folder(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "lib.py").write_text("outside\n", encoding="utf-8")
    before = _snapshot(folder)
    change(folder, outside)

    assert kept.restore() is True

    assert _snapshot(folder) == before
    assert (outside / "lib.py").read_text() == "outside\n"


@pytest.mark.spec063_AC3
def test_what_a_test_added_is_removed_without_copying_again(tmp_path: Path) -> None:
    """New entries go; the files that were there stay the very same, so nothing is built again."""
    folder, kept = _folder(tmp_path)
    outside = tmp_path / "outside"
    outside.write_text("kept", encoding="utf-8")
    before = _snapshot(folder)
    times = (folder / "app.py").stat().st_ctime_ns
    (folder / "new" / "deeper").mkdir(parents=True)
    (folder / "new" / "deeper" / "conftest.py").write_text("x", encoding="utf-8")
    (folder / "link").symlink_to(outside)

    assert kept.restore() is False

    assert _snapshot(folder) == before
    assert (folder / "app.py").stat().st_ctime_ns == times
    assert outside.read_text() == "kept"
