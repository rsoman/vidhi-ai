"""Runs a command of Claude Code in the team's container instead of on this machine.

Claude Code hands each command to a wrapper as one line. The wrapper waits while the container is
frozen, runs the line inside with only the container's own settings, and brings back the folder
the command ended in, when that folder belongs to the step.
"""

import os
import re
import shlex
import subprocess
import sys
import time
import uuid
from pathlib import Path

from vidhi.adapters import box_supervise, docker
from vidhi.adapters.freeze import Freeze
from vidhi.services.box_guard import BROKEN, BROKEN_FILE, BoxSettings, load_box

# The end of a line of Claude Code, which saves the current folder in a file of its own.
SAVES_FOLDER = re.compile(r"&& pwd -P >\| (\S+)\s*\Z")
WRAPPER = "shell"
# The exit code of a command that could not be run.
NOT_RUN = 126
WAIT_SECONDS = 10 * 60
LOOK_SECONDS = 0.05
# The longest folder name that is read back.
LONGEST = 4096


def wrapper_script(folder: Path) -> Path:
    """Write the program Claude Code starts for each command. It loads nothing from the folder it
    starts in, which the team writes."""
    script = folder / WRAPPER
    words = [sys.executable, "-I", "-m", "vidhi.cli.box_shell", str(folder)]
    script.write_text(f'#!/bin/sh\nexec {shlex.join(words)} "$1"\n', encoding="utf-8")
    script.chmod(0o755)
    return script


def run_line(folder: Path, line: str) -> int:
    """Run one line in the container and give its exit code. Anything that goes wrong ends the
    step, and nothing ever runs outside."""
    try:
        if (folder / BROKEN_FILE).exists():
            return _refuse()
        box = load_box(folder)
        found = SAVES_FOLDER.search(line)
        if found is None:
            return _run_inside(folder, box, line)
        mark = box.temp / f".cwd-{uuid.uuid4().hex}"
        line = line[: found.start(1)] + shlex.quote(str(mark))
        code = _run_inside(folder, box, line)
        _carry_folder(box, mark, Path(found[1]))
        return code
    except Exception as error:  # fail closed on anything unexpected
        (folder / BROKEN_FILE).touch()
        print(f"The command could not be run: {error}", file=sys.stderr)  # noqa: T201
        return NOT_RUN


def _refuse() -> int:
    """Say that the step is over."""
    print(BROKEN, file=sys.stderr)  # noqa: T201
    return NOT_RUN


def _run_inside(folder: Path, box: BoxSettings, line: str) -> int:
    """Run the line in the container, after any freeze. A try that did not start because of a
    freeze is made again."""
    freeze = Freeze(folder, box.name)
    env = {**dict(box.env), "TMPDIR": str(box.temp)}
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline and not (folder / BROKEN_FILE).exists():
        if freeze.held():
            time.sleep(LOOK_SECONDS)
            continue
        started = box.temp / f".started-{uuid.uuid4().hex}"
        source = Path(box_supervise.__file__).read_text(encoding="utf-8")
        words = [box.python, "-I", "-c", source, line, str(started)]
        command = docker.exec_command(box.name, _here(box), env, words, keep_input=True)
        code = _exec(command)
        if started.exists():
            started.unlink()
            return code
        if not freeze.held() and docker.is_paused(box.name) is not True:
            break
        time.sleep(LOOK_SECONDS)
    (folder / BROKEN_FILE).touch()
    return _refuse()


def _exec(command: list[str]) -> int:
    """Run the command line, with its input held open so that its end is noticed inside."""
    with subprocess.Popen(command, stdin=subprocess.PIPE) as process:  # noqa: S603
        return process.wait()


def _here(box: BoxSettings) -> str:
    """The folder Claude Code is in, when it is one of the step's, else the clone."""
    here = Path.cwd().resolve()
    return str(here if _of_the_step(box, here) else box.clone)


def _of_the_step(box: BoxSettings, folder: Path) -> bool:
    """Whether a real folder lies in the clone or in the team's temporary folder."""
    return any(folder.is_relative_to(root.resolve()) for root in (box.clone, box.temp))


def _carry_folder(box: BoxSettings, mark: Path, target: Path) -> None:
    """Write the folder the command ended in where Claude Code reads it. The team writes the mark,
    so it is read as a plain file and believed only about the step's own folders."""
    try:
        handle = os.open(mark, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return
    try:
        said = os.read(handle, LONGEST).decode("utf-8", errors="replace").removesuffix("\n")
    except OSError:
        return
    finally:
        os.close(handle)
        mark.unlink(missing_ok=True)
    if "\n" in said or not os.path.isabs(said) or target.parent != box.claude_temp:
        return
    end = Path(os.path.realpath(said))
    if str(end) == said and end.is_dir() and _of_the_step(box, end):
        target.write_text(f"{said}\n", encoding="utf-8")
