"""The hook launcher: vidhi installed once per version into the plugin's data folder (the owner
chose this on 2026-12-14).

Why: the guard hook runs before every tool call. Started through `uvx`, a cached call still takes
about 0.67 s on Windows (owner's measurement, 2026-12-07). A console script in a venv starts at
Python's own speed. The SessionStart hook still starts through `uvx` (once per session) and calls
ensure_launcher; the PreToolUse and UserPromptExpansion hooks call the launcher directly.

Why one path for every OS: an exec-form hook names one executable and Claude Code starts it with
no shell, so hooks.json cannot pick a path per OS. The launcher is always
`<data>/venv-X.Y.Z/Scripts/harness-hook.exe`. On Windows that is where the installer puts the real
entry point; on Linux and macOS a symbolic link there points at `bin/harness-hook`. A file name
ending in `.exe` is just a name on those systems.

Why per version: Claude Code keeps the plugin's data folder across plugin updates, so a new
version must not run the old version's code.
"""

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
    """The launcher's path for this version, the same on every OS (see the module docstring)."""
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
    """Make sure this version's launcher is installed, and return its path.

    Why the lock: two sessions can start at once (an owner's session and a harness-step run), and
    two installs into one folder would corrupt it.

    How:
    1. finished already (the done mark exists): return at once, running nothing;
    2. take the lock (a file created only if absent). If another session holds it, wait for that
       install to finish, up to `wait` seconds; a lock older than ten minutes is from a killed
       session and is taken over;
    3. remove any half-finished venv, then `uv venv` and `uv pip install <plugin root>` into it;
    4. on Linux and macOS, link Scripts/harness-hook.exe to bin/harness-hook;
    5. write the done mark, release the lock. On failure, remove the venv so the next session
       tries again, and raise with the failing command and its output.
    """
    venv = _venv(data_dir, version)
    if (venv / DONE_MARK).is_file():
        return launcher_path(data_dir, version)
    data_dir.mkdir(parents=True, exist_ok=True)
    lock = data_dir / f"venv-{version}.lock"
    if not _take_lock(lock, venv, wait):
        if (venv / DONE_MARK).is_file():
            return launcher_path(data_dir, version)
        raise LauncherError(
            f"another session is installing vidhi {version} into {venv}; wait for it to finish "
            f"and start again, or delete {lock} if no session is running."
        )
    try:
        _install(plugin_root, venv, run=run, windows=windows)
    except LauncherError:
        shutil.rmtree(venv, ignore_errors=True)
        raise
    finally:
        lock.unlink(missing_ok=True)
    return launcher_path(data_dir, version)


def _venv(data_dir: Path, version: str) -> Path:
    """This version's venv folder inside the plugin's data folder."""
    return data_dir / f"venv-{version}"


def _take_lock(lock: Path, venv: Path, wait: float) -> bool:
    """Create the lock file; True once this session holds it, False if it waited in vain.

    How: os.open with O_CREAT | O_EXCL creates the file only if it is absent, in one step, so two
    sessions cannot both succeed. While another session holds it: stop early if its install
    finishes (the done mark appears), take over a stale lock, else poll until `wait` runs out.
    """
    deadline = time.monotonic() + wait
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            pass
        if (venv / DONE_MARK).is_file():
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


def _install(plugin_root: Path, venv: Path, *, run: Runner, windows: bool) -> None:
    """Create the venv, install vidhi from the plugin folder, link the launcher, mark it done.

    The venv is built in its final place, not built elsewhere and moved: a venv's scripts name its
    Python by absolute path, so a moved venv would not run.
    """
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
    (venv / DONE_MARK).write_text("", encoding="utf-8")


def _run_step(run: Runner, command: list[str], name: str) -> None:
    """Run one install command; raise with its name and output if it fails."""
    code, output = run(command)
    if code != 0:
        raise LauncherError(f"{name} failed (exit {code}): {output.strip()}")


def run_command(command: Sequence[str]) -> tuple[int, str]:
    """The real runner: run the command and return its exit code and combined output.

    The output is read as UTF-8, with bytes that are not valid UTF-8 shown as a replacement mark.
    A missing uv shows as exit 127 with a message saying to install it, rather than a traceback.
    """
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
