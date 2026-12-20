"""Programs the harness starts are read and written as UTF-8 on every platform (issue #90).

On Windows, Python reads a child process's text output with the computer's code page (often
cp1252) unless told otherwise. A Hindi line, an emoji or an accented name from Claude Code, gh, uv
or the project's own commands then comes back garbled, or the read crashes. These tests start real
child processes (this test's own Python) that print such text, so they show the same result on
Windows, macOS and Linux.
"""

import ast
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from vidhi.adapters import launcher, processes
from vidhi.adapters.claude_cli import run_claude_process
from vidhi.adapters.github_cli import GhCli

# Text in three scripts plus an emoji, none of which the Windows code page cp1252 can hold whole.
WORDS = "résumé हिन्दी 🙂"
# 0x81 is not valid UTF-8 on its own, and cp1252 has no character for it either.
BAD_BYTE = b"\x81"
# What a reader should give back for WORDS followed by the bad byte.
EXPECTED = WORDS + "\ufffd"

# A child program that writes WORDS and the bad byte as raw bytes, so no encoding of the child's
# own console gets in the way. The stream it writes to is the first argument.
PRINTER = (
    "import sys\n"
    "stream = sys.stdout if sys.argv[1] == 'out' else sys.stderr\n"
    f"stream.buffer.write({(WORDS.encode('utf-8') + BAD_BYTE)!r})\n"
    "stream.flush()\n"
    "sys.exit(int(sys.argv[2]))\n"
)

# A stand-in for gh: reads the JSON body on standard input and answers with the same JSON, written
# as raw UTF-8 the way gh prints GitHub's answers.
ECHO = (
    "import json, sys\n"
    "body = json.loads(sys.stdin.buffer.read().decode('utf-8'))\n"
    "sys.stdout.buffer.write(json.dumps(body, ensure_ascii=False).encode('utf-8'))\n"
)

SOURCE = Path(__file__).resolve().parents[1] / "src" / "vidhi"
REAL_RUN = subprocess.run


def _printer(stream: str = "out", code: int = 0) -> list[str]:
    """The command that runs PRINTER, writing to stdout ("out") or stderr ("err") and exiting
    with code."""
    return [sys.executable, "-c", PRINTER, stream, str(code)]


def _gh_runs(monkeypatch: pytest.MonkeyPatch, program: str, *args: str) -> list[dict[str, Any]]:
    """Make every `gh` the gh adapter starts run program instead, with the adapter's own settings.

    The adapter's call goes to the real subprocess.run, so its encoding settings are what reads
    the answer; only the program changes. Returns the list each call's keyword arguments are
    added to.
    """
    seen: list[dict[str, Any]] = []

    def run(command: list[str], **kwargs: Any) -> Any:
        """Record the keyword arguments, then run program in place of gh."""
        seen.append(kwargs)
        return REAL_RUN([sys.executable, "-c", program, *args], **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    return seen


def _recorded(monkeypatch: pytest.MonkeyPatch, call: Callable[[], object]) -> dict[str, Any]:
    """The keyword arguments call passes to subprocess.run, which is stubbed to succeed."""
    seen: list[dict[str, Any]] = []

    def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        """Record the keyword arguments and answer as a program that printed nothing."""
        seen.append(kwargs)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(subprocess, "run", run)
    call()
    assert len(seen) == 1
    return seen[0]


@pytest.mark.spec021_AC1
@pytest.mark.spec021_AC2
@pytest.mark.spec021_AC3
@pytest.mark.spec021_AC5
@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda: run_claude_process(["claude"], {}), id="claude"),
        pytest.param(lambda: GhCli().api("POST", "repos/a/b/issues", {"body": WORDS}), id="gh"),
        pytest.param(lambda: launcher.run_command(["uv", "--version"]), id="uv"),
        pytest.param(lambda: processes.run_command(["pytest"], cwd=Path.cwd()), id="project"),
    ],
)
def test_each_adapter_reads_and_writes_utf8(
    monkeypatch: pytest.MonkeyPatch, call: Callable[[], object]
) -> None:
    """Each adapter tells Python the encoding, so the computer's code page is never used."""
    kwargs = _recorded(monkeypatch, call)
    assert kwargs.get("encoding") == "utf-8"
    assert kwargs.get("errors") == "replace"


@pytest.mark.spec021_AC1
@pytest.mark.spec021_AC4
@pytest.mark.spec021_AC6
def test_claude_output_in_any_language_is_read_unchanged() -> None:
    """What Claude Code prints reaches the harness exactly, a bad byte as a replacement mark."""
    output = run_claude_process(_printer(), dict(os.environ))
    assert output.stdout == EXPECTED


@pytest.mark.spec021_AC1
@pytest.mark.spec021_AC4
@pytest.mark.spec021_AC6
def test_claude_error_text_in_any_language_is_read_unchanged() -> None:
    """Claude Code's error text is read the same way as its output."""
    output = run_claude_process(_printer("err", 1), dict(os.environ))
    assert output.stderr == EXPECTED


@pytest.mark.spec021_AC2
@pytest.mark.spec021_AC6
def test_a_body_in_any_language_goes_to_gh_and_back_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A comment body with Hindi and an emoji reaches gh, and gh's answer is read back exactly."""
    _gh_runs(monkeypatch, ECHO)
    body = {"body": f"Finding in {WORDS}"}
    result = GhCli().api("POST", "repos/a/b/issues/1/comments", body)
    assert result.ok, result.error
    assert result.data == body


@pytest.mark.spec021_AC3
@pytest.mark.spec021_AC4
@pytest.mark.spec021_AC6
def test_a_gh_message_in_any_language_is_shown_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    """gh's error text keeps its characters, and a bad byte in it does not stop the call."""
    _gh_runs(monkeypatch, PRINTER, "err", "1")
    result = GhCli().api("GET", "repos/a/b")
    assert not result.ok
    assert result.error == EXPECTED


@pytest.mark.spec021_AC3
@pytest.mark.spec021_AC4
@pytest.mark.spec021_AC6
def test_uv_output_in_any_language_is_shown_unchanged() -> None:
    """The install step's runner gives back uv's output with its characters unchanged."""
    assert launcher.run_command(_printer()) == (0, EXPECTED)


@pytest.mark.spec021_AC4
@pytest.mark.spec021_AC5
@pytest.mark.spec021_AC6
def test_the_project_command_never_fails_because_of_what_it_prints(tmp_path: Path) -> None:
    """A test command that prints any language and a bad byte still gives its own exit code."""
    assert processes.run_command(_printer(), cwd=tmp_path) == 0
    assert processes.run_command(_printer("err", 3), cwd=tmp_path) == 3


def _text_calls_without_encoding(path: Path) -> list[int]:
    """The line of every call in path that asks for text mode but names no encoding.

    How: walk the parsed file; a call with text=True or universal_newlines=True, and no encoding=
    or no errors= keyword, is one Python would read with the computer's code page.
    """
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Call):
            continue
        names = {keyword.arg for keyword in node.keywords}
        text_mode = any(
            keyword.arg in ("text", "universal_newlines")
            and isinstance(keyword.value, ast.Constant)
            and keyword.value.value is True
            for keyword in node.keywords
        )
        if text_mode and not {"encoding", "errors"} <= names:
            found.append(node.lineno)
    return found


@pytest.mark.spec021_AC6
def test_no_program_is_read_with_the_code_page() -> None:
    """No module starts a program in text mode without naming the encoding, so a new adapter
    cannot bring the problem back."""
    offenders = {
        str(path.relative_to(SOURCE)): lines
        for path in sorted(SOURCE.rglob("*.py"))
        if (lines := _text_calls_without_encoding(path))
    }
    assert offenders == {}
