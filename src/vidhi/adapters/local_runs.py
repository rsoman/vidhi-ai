"""Runs one test file on this computer, with an empty home folder and no keys."""

import stat
import tempfile
from collections.abc import Mapping
from pathlib import Path

from vidhi.adapters.claude_cli import BASICS
from vidhi.adapters.processes import TimedOut, run_limited
from vidhi.core.project import Runner
from vidhi.core.test_runs import NOT_A_FILE, REPORT_BYTES, TOO_LARGE, FileRun, stopped_file

# The folders a program looks for in its home on Windows and Linux.
HOME_FOLDERS = ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA")


def run_file(
    checkout: Path, runner: Runner, path: str, *, source: Mapping[str, str], seconds: int
) -> FileRun:
    """Run one test file in the checkout and return how it ended. source is the harness's own
    settings, of which only the basic ones are passed on."""
    cwd = checkout / runner.cwd
    relative = (checkout / path).relative_to(cwd).as_posix()
    with tempfile.TemporaryDirectory(prefix="vidhi-test-", ignore_cleanup_errors=True) as folder:
        home, report = Path(folder) / "home", Path(folder) / "report.xml"
        home.mkdir()
        command = [
            part.replace("{path}", relative).replace("{junit}", str(report))
            for part in (*runner.command, *runner.junit)
        ]
        env = {name: source[name] for name in BASICS if name in source}
        env.update({n: v.replace("{junit}", str(report)) for n, v in runner.env.items()})
        env.update(dict.fromkeys(HOME_FOLDERS, str(home)))
        # Keeps Python from leaving compiled files among the project's files.
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            code = run_limited(command, cwd=cwd, env=env, seconds=seconds)
        except TimedOut:
            return stopped_file(seconds)
        return read_report(code == 0, report)


def read_report(passed: bool, report: Path) -> FileRun:
    """The run with its report. The test wrote the report, so it is read only when it is an
    ordinary file of a modest size."""
    try:
        found = report.lstat()
    except FileNotFoundError:
        return FileRun(passed)
    except OSError:
        return FileRun(False, problem=NOT_A_FILE)
    if not stat.S_ISREG(found.st_mode):
        return FileRun(False, problem=NOT_A_FILE)
    if found.st_size > REPORT_BYTES:
        return FileRun(False, problem=TOO_LARGE)
    try:
        text = report.read_text(encoding="utf-8", errors="replace")
    except OSError:
        # The test took away the right to read its own report.
        return FileRun(False, problem=NOT_A_FILE)
    return FileRun(passed, text)
