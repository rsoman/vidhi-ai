"""Installs vidhi once per version, so the guard starts fast before every tool call."""

import hashlib
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Sequence
from pathlib import Path

# Written last, so its presence means the install finished (a killed session leaves none).
DONE_MARK = ".vidhi-launcher-complete"
# A lock older than this belongs to a session that was killed mid-install, so it is taken over.
STALE_LOCK_SECONDS = 600.0
# How often a waiting session looks for the other session's finished install.
POLL_SECONDS = 0.5

Runner = Callable[[Sequence[str]], tuple[int, str]]


class LauncherError(Exception):
    """The launcher could not be installed; the message says which step failed and why."""


def launcher_path(data_dir: Path, version: str) -> Path:
    """The launcher's path for this version, the same on every system."""
    # hooks.json can only name one path, so Linux and macOS get a link with the Windows name. One
    # folder per version, because the data folder survives a plugin update.
    return _venv(data_dir, version) / "Scripts" / "harness-hook.exe"


# Exempt from the argument limit: the runner and the platform are passed in so tests can
# fake them; all but the first three are named at every call.
def ensure_launcher(  # noqa: PLR0913
    plugin_root: Path,
    data_dir: Path,
    version: str,
    *,
    run: Runner,
    windows: bool,
    wait: float = 300,
) -> Path:
    """Install this version's launcher if needed, and return its path. It is installed again when
    the plugin's files changed. A lock stops two sessions from installing at once.
    """
    venv = _venv(data_dir, version)
    files = _fingerprint(plugin_root)
    if _is_installed(venv, files):
        return launcher_path(data_dir, version)
    data_dir.mkdir(parents=True, exist_ok=True)
    lock = data_dir / f"venv-{version}.lock"
    if not _take_lock(lock, venv, files, wait):
        if _is_installed(venv, files):
            return launcher_path(data_dir, version)
        raise LauncherError(
            f"another session is installing vidhi {version} into {venv}; wait for it to finish "
            f"and start again, or delete {lock} if no session is running."
        )
    try:
        _install(plugin_root, venv, files, run=run, windows=windows)
    except LauncherError:
        shutil.rmtree(venv, ignore_errors=True)
        raise
    finally:
        lock.unlink(missing_ok=True)
    return launcher_path(data_dir, version)


def _venv(data_dir: Path, version: str) -> Path:
    """This version's venv folder inside the plugin's data folder."""
    return data_dir / f"venv-{version}"


def _fingerprint(plugin_root: Path) -> str:
    """A short text that changes whenever one of the plugin's Python files does."""
    source = plugin_root / "src"
    digest = hashlib.sha256()
    for path in sorted(source.rglob("*.py")):
        content = hashlib.sha256(path.read_bytes()).hexdigest()
        digest.update(f"{path.relative_to(source).as_posix()} {content}\n".encode())
    return digest.hexdigest()


def _is_installed(venv: Path, files: str) -> bool:
    """Whether an install from these files finished."""
    mark = venv / DONE_MARK
    return mark.is_file() and mark.read_text(encoding="utf-8") == files


def _take_lock(lock: Path, venv: Path, files: str, wait: float) -> bool:
    """Create the lock file. True once this session holds it, False if it gave up waiting."""
    deadline = time.monotonic() + wait
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            pass
        if _is_installed(venv, files):
            return False
        if _is_stale(lock):
            lock.unlink(missing_ok=True)
            continue
        if time.monotonic() >= deadline:
            return False
        time.sleep(POLL_SECONDS)


def _is_stale(lock: Path) -> bool:
    """Whether the lock is older than STALE_LOCK_SECONDS. A lock that vanished is not stale."""
    try:
        age = time.time() - lock.stat().st_mtime
    except FileNotFoundError:
        return False
    return age > STALE_LOCK_SECONDS


def _install(plugin_root: Path, venv: Path, files: str, *, run: Runner, windows: bool) -> None:
    """Install vidhi where it will run, because a moved install does not work."""
    shutil.rmtree(venv, ignore_errors=True)
    _run_step(run, ["uv", "venv", "--quiet", str(venv)], "uv venv")
    python = venv / ("Scripts/python.exe" if windows else "bin/python")
    _run_step(
        run,
        ["uv", "pip", "install", "--quiet", "--python", str(python), str(plugin_root)],
        "uv pip install",
    )
    if not windows:
        scripts = venv / "Scripts"
        scripts.mkdir(exist_ok=True)
        # Relative, so the link still works if the data folder is reached by another path.
        (scripts / "harness-hook.exe").symlink_to(Path("..") / "bin" / "harness-hook")
    if not (venv / "Scripts" / "harness-hook.exe").exists():
        raise LauncherError(f"uv pip install did not create {venv / 'Scripts'}/harness-hook.exe.")
    (venv / DONE_MARK).write_text(files, encoding="utf-8")


def _run_step(run: Runner, command: list[str], name: str) -> None:
    """Run one install command; raise with its name and output if it fails."""
    code, output = run(command)
    if code != 0:
        raise LauncherError(f"{name} failed (exit {code}): {output.strip()}")


def run_command(command: Sequence[str]) -> tuple[int, str]:
    """Run a command and return its exit code and output. A missing uv gives a message."""
    try:
        # UTF-8 on every platform, so a message from uv keeps its characters on Windows too.
        result = subprocess.run(  # noqa: S603 (a fixed uv command, no shell)
            list(command),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError:
        return 127, f"{command[0]} was not found on PATH: install uv (https://docs.astral.sh/uv/)."
    return result.returncode, result.stdout + result.stderr
