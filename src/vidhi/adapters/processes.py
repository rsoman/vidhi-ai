"""Runs the owner's own commands, such as the project's test runner."""

import os
import signal
import subprocess
import sys
import threading
from collections.abc import Generator, Mapping
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import IO, Any


def run_command(command: list[str], *, cwd: Path, env: Mapping[str, str] | None = None) -> int:
    """Run a command, throw away its output and return its exit code."""
    result = subprocess.run(  # noqa: S603 (the owner's command from the settings, no shell)
        command,
        cwd=cwd,
        env=None if env is None else dict(env),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return result.returncode


class TimedOut(Exception):
    """A command did not finish in time and was stopped."""


def run_limited(
    command: list[str],
    *,
    cwd: Path,
    env: Mapping[str, str],
    seconds: int,
    log: IO[bytes] | None = None,
) -> int:
    """Run a command with a time limit and return its exit code. Its output is thrown away,
    unless a log is given. However it
    ends, what it started and left running is stopped too. On Windows that is only so for a command
    that had to be stopped."""
    with endings_raise():
        process = subprocess.Popen(  # noqa: S603 (the owner's command from the settings, no shell)
            command,
            cwd=cwd,
            env=dict(env),
            stdin=subprocess.DEVNULL,
            stdout=log or subprocess.DEVNULL,
            stderr=log or subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            return process.wait(timeout=seconds)
        except subprocess.TimeoutExpired as stopped:
            raise TimedOut from stopped
        finally:
            stop_group(process)


@contextmanager
def endings_raise() -> Generator[None]:
    """Turn a request to end the harness into an error, so the running command is stopped first.
    The command has its own process group, so the request does not reach it by itself."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def end(number: int, frame: object) -> None:
        """Leave with the exit code a shell gives for this signal."""
        raise SystemExit(128 + number)

    names = ("SIGTERM", "SIGHUP")
    numbers = [getattr(signal, name) for name in names if hasattr(signal, name)]
    # A signal the caller chose to ignore, as under nohup, stays ignored.
    before = {
        number: signal.signal(number, end)
        for number in numbers
        if signal.getsignal(number) != signal.SIG_IGN
    }
    try:
        yield
    finally:
        for number, handler in before.items():
            signal.signal(number, handler)


def stop_group(process: "subprocess.Popen[Any]") -> None:
    """Stop a command together with the programs it started."""
    if sys.platform != "win32":
        # There is nothing left to stop when the group is already gone.
        with suppress(OSError):
            os.killpg(process.pid, signal.SIGKILL)
    elif process.poll() is None:
        kill = ["taskkill", "/F", "/T", "/PID", str(process.pid)]
        subprocess.run(kill, capture_output=True, check=False)  # noqa: S603 (fixed command)
    process.wait()


def run_captured(command: list[str], *, cwd: Path) -> tuple[int, str]:
    """Run a command and return its exit code and everything it printed."""
    try:
        result = subprocess.run(  # noqa: S603 (a fixed command, values only as arguments)
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except OSError as error:
        return 1, f"{command[0]} could not be started: {error}"
    return result.returncode, (result.stdout + result.stderr).strip()
