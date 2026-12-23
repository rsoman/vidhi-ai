"""The hook launcher: vidhi installed once per version into the plugin's data folder (ADR 0003,
section 2 amendments; owner decision 2026-12-14).

Why: hooks run before every tool call, and `uvx` costs about 0.67 s a call on Windows once cached.
A plain executable in a venv starts at Python's own speed. Exec-form hooks need one fixed path on
every OS, so the launcher is always `venv-X.Y.Z/Scripts/harness-hook.exe`: Windows puts the real
entry point there, and on Linux and macOS a link there points at `bin/harness-hook`.

The tests use a fake command runner that lays out the files uv would, so they run without uv or
network; the real install is checked by hand on each OS.
"""

import os
import subprocess
import tomllib
from collections.abc import Sequence
from pathlib import Path

import pytest

from vidhi.adapters.launcher import LauncherError, ensure_launcher, launcher_path

VERSION = "0.1.0"


class FakeUv:
    """Records the commands and creates the files `uv venv` and `uv pip install` would."""

    def __init__(self, *, windows: bool, fail_on: str = "") -> None:
        """windows picks the venv layout; fail_on names a command word that fails ("pip")."""
        self.windows = windows
        self.fail_on = fail_on
        self.calls: list[list[str]] = []

    def __call__(self, command: Sequence[str]) -> tuple[int, str]:
        """Run one fake command and return (exit code, output)."""
        words = list(command)
        self.calls.append(words)
        if self.fail_on and self.fail_on in words:
            return 1, f"uv {self.fail_on} failed: no network"
        if words[1] == "venv":
            venv = Path(words[-1])
            (venv / ("Scripts" if self.windows else "bin")).mkdir(parents=True)
        if words[1] == "pip":
            venv = Path(words[words.index("--python") + 1]).parents[1]
            if self.windows:
                (venv / "Scripts" / "harness-hook.exe").write_text("exe", encoding="utf-8")
            else:
                script = venv / "bin" / "harness-hook"
                script.write_text("#!/bin/sh\necho hook\n", encoding="utf-8")
                script.chmod(0o755)
        return 0, ""


def test_the_launcher_path_is_the_same_on_every_os(tmp_path: Path) -> None:
    assert launcher_path(tmp_path, VERSION) == (
        tmp_path / f"venv-{VERSION}" / "Scripts" / "harness-hook.exe"
    )


@pytest.mark.skipif(os.name == "nt", reason="links are made only on Linux and macOS")
def test_a_first_session_installs_vidhi_and_links_the_launcher(tmp_path: Path) -> None:
    uv = FakeUv(windows=False)
    path = ensure_launcher(tmp_path / "plugin", tmp_path / "data", VERSION, run=uv, windows=False)
    assert path == launcher_path(tmp_path / "data", VERSION)
    assert path.is_symlink()
    assert path.resolve() == (tmp_path / "data" / f"venv-{VERSION}" / "bin" / "harness-hook")
    assert [call[1] for call in uv.calls] == ["venv", "pip"]
    assert str(tmp_path / "plugin") in uv.calls[1]


def test_on_windows_the_entry_point_itself_is_the_launcher(tmp_path: Path) -> None:
    uv = FakeUv(windows=True)
    path = ensure_launcher(tmp_path / "plugin", tmp_path / "data", VERSION, run=uv, windows=True)
    assert path.read_text(encoding="utf-8") == "exe"
    assert not path.is_symlink()
    python = uv.calls[1][uv.calls[1].index("--python") + 1]
    assert python.endswith(os.path.join("Scripts", "python.exe"))


def test_a_later_session_runs_nothing(tmp_path: Path) -> None:
    uv = FakeUv(windows=True)
    ensure_launcher(tmp_path / "plugin", tmp_path / "data", VERSION, run=uv, windows=True)
    uv.calls.clear()
    ensure_launcher(tmp_path / "plugin", tmp_path / "data", VERSION, run=uv, windows=True)
    assert uv.calls == []


def test_each_version_gets_its_own_venv(tmp_path: Path) -> None:
    uv = FakeUv(windows=True)
    ensure_launcher(tmp_path / "plugin", tmp_path / "data", VERSION, run=uv, windows=True)
    newer = ensure_launcher(tmp_path / "plugin", tmp_path / "data", "0.2.0", run=uv, windows=True)
    assert newer == launcher_path(tmp_path / "data", "0.2.0")
    assert len(uv.calls) == 4


def test_a_half_finished_install_is_redone(tmp_path: Path) -> None:
    """A session killed during the install leaves a venv with no completion mark."""
    (tmp_path / "data" / f"venv-{VERSION}" / "Scripts").mkdir(parents=True)
    (tmp_path / "data" / f"venv-{VERSION}" / "Scripts" / "stale.txt").write_text("x", "utf-8")
    uv = FakeUv(windows=True)
    path = ensure_launcher(tmp_path / "plugin", tmp_path / "data", VERSION, run=uv, windows=True)
    assert path.is_file()
    assert not (path.parent / "stale.txt").exists()


def test_a_failed_install_says_what_failed_and_leaves_no_launcher(tmp_path: Path) -> None:
    uv = FakeUv(windows=True, fail_on="pip")
    with pytest.raises(LauncherError, match="no network") as raised:
        ensure_launcher(tmp_path / "plugin", tmp_path / "data", VERSION, run=uv, windows=True)
    assert "uv pip install" in str(raised.value)
    assert not launcher_path(tmp_path / "data", VERSION).exists()


def test_a_session_waits_for_another_sessions_install_and_then_gives_up(tmp_path: Path) -> None:
    """Two sessions starting at once must not install into the same folder together."""
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / f"venv-{VERSION}.lock").write_text("", encoding="utf-8")
    uv = FakeUv(windows=True)
    with pytest.raises(LauncherError, match="another session"):
        ensure_launcher(
            tmp_path / "plugin", tmp_path / "data", VERSION, run=uv, windows=True, wait=0
        )
    assert uv.calls == []


def test_a_lock_left_by_a_killed_session_is_taken_over(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    lock = tmp_path / "data" / f"venv-{VERSION}.lock"
    lock.write_text("", encoding="utf-8")
    old = lock.stat().st_mtime - 3600
    os.utime(lock, (old, old))
    uv = FakeUv(windows=True)
    path = ensure_launcher(tmp_path / "plugin", tmp_path / "data", VERSION, run=uv, windows=True)
    assert path.is_file()
    assert not lock.exists()


def _plugin(root: Path, text: str) -> Path:
    """A plugin folder with one source file."""
    source = root / "plugin" / "src" / "vidhi" / "guard.py"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(text, encoding="utf-8")
    return root / "plugin"


@pytest.mark.spec052_AC9
def test_a_guard_from_older_files_of_the_same_version_is_installed_again(tmp_path: Path) -> None:
    uv = FakeUv(windows=True)
    data = tmp_path / "data"
    ensure_launcher(_plugin(tmp_path, "one"), data, VERSION, run=uv, windows=True)
    ensure_launcher(_plugin(tmp_path, "two"), data, VERSION, run=uv, windows=True)
    assert [call[1] for call in uv.calls] == ["venv", "pip", "venv", "pip"]
    ensure_launcher(_plugin(tmp_path, "two"), data, VERSION, run=uv, windows=True)
    assert len(uv.calls) == 4


PROJECT = """[project]
name = "stale-check"
version = "0.1.0"
[project.scripts]
stale-check = "stale_check:main"
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
"""


def _start(folder: Path, says: str) -> subprocess.CompletedProcess[str]:
    """Write the package so that it prints this, then start it from its folder."""
    source = folder / "src" / "stale_check" / "__init__.py"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(f"def main():\n    print({says!r})\n", encoding="utf-8")
    command = ["uvx", "--from", str(folder), "stale-check"]
    return subprocess.run(command, capture_output=True, text=True, check=False)


@pytest.mark.spec052_AC9
def test_a_command_started_from_a_changed_folder_runs_the_new_code(tmp_path: Path) -> None:
    """Uses this project's own uv setting, because without it uv runs the old code."""
    settings = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    keys = ", ".join(
        f'{{ file = "{key["file"]}" }}' for key in settings["tool"]["uv"]["cache-keys"]
    )
    text = f"{PROJECT}[tool.uv]\ncache-keys = [{keys}]\n"
    (tmp_path / "pyproject.toml").write_text(text, encoding="utf-8")
    first = _start(tmp_path, "one")
    if first.returncode != 0:
        pytest.skip(f"uv cannot build a package here: {first.stderr[-200:]}")
    assert first.stdout.strip() == "one"
    assert _start(tmp_path, "two").stdout.strip() == "two"
