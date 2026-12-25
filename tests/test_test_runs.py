"""Test runs the harness starts: no keys, an empty home folder and a time limit."""

import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from vidhi.core.project import Runner
from vidhi.core.test_runs import CHECK_SECONDS, FILE_SECONDS
from vidhi.services.test_runner import CheckRun

REPORT_SCRIPT = """
import json, os, sys, time
from pathlib import Path

mode, report = sys.argv[1], Path(sys.argv[2])
if mode == "sleep":
    time.sleep(30)
if mode == "nap":
    time.sleep(3)
if mode == "leave":
    import subprocess
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    Path(__file__).with_name("child.pid").write_text(str(child.pid))
if mode == "child":
    import subprocess
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    Path(__file__).with_name("child.pid").write_text(str(child.pid))
    time.sleep(30)
if mode == "homes":
    names = ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA")
    report.write_text(json.dumps([os.environ.get(n) for n in names]), encoding="utf-8")
elif mode == "link":
    report.symlink_to(__file__)
elif mode == "big":
    report.write_bytes(b"x" * (10 * 1024 * 1024 + 1))
else:
    home = Path(os.environ.get("HOME") or os.environ["USERPROFILE"])
    seen = {"env": sorted(os.environ), "home": sorted(p.name for p in home.iterdir())}
    report.write_text(json.dumps(seen), encoding="utf-8")
"""


def _runner(tmp_path: Path, mode: str) -> Runner:
    """A kind of test whose tool is a small script that behaves as the mode says."""
    script = tmp_path / "tool.py"
    script.write_text(REPORT_SCRIPT, encoding="utf-8")
    command = (sys.executable, str(script), mode, "{junit}")
    return Runner("tests/", ".", command, ())


def _checkout(tmp_path: Path) -> Path:
    """A folder with one test file in it."""
    checkout = tmp_path / "checkout"
    (checkout / "tests").mkdir(parents=True)
    (checkout / "tests" / "test_a.py").write_text("", encoding="utf-8")
    return checkout


@pytest.mark.spec063_AC1
@pytest.mark.spec063_AC12
def test_a_test_run_is_given_no_key_and_an_empty_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Neither a key nor anything from the owner's home reaches a test."""
    keys = ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "GH_TOKEN", "GITHUB_TOKEN",
            "VIDHI_AGENT_TOKEN", "VIDHI_AGENT_KEY", "SOME_OTHER_SECRET")  # fmt: skip
    for name in keys:
        monkeypatch.setenv(name, "made-up")
    owner_home = tmp_path / "owner"
    owner_home.mkdir()
    (owner_home / ".netrc").write_text("made-up", encoding="utf-8")
    monkeypatch.setenv("HOME", str(owner_home))

    run = CheckRun().run(_checkout(tmp_path), _runner(tmp_path, "look"), "tests/test_a.py")

    assert run.report is not None
    seen = json.loads(run.report)
    assert not set(keys) & set(seen["env"])
    assert ".netrc" not in seen["home"]


@pytest.mark.spec063_AC3
@pytest.mark.parametrize(
    ("mode", "message"),
    [
        ("link", "The test report was not read: it is not an ordinary file."),
        ("big", "The test report was not read: it is larger than 10 MB."),
    ],
)
def test_a_report_that_is_not_a_small_ordinary_file_is_not_read(
    tmp_path: Path, mode: str, message: str
) -> None:
    """A link or a very large file in the report's place is refused."""
    if mode == "link" and sys.platform == "win32":
        pytest.skip("making a link needs a special right on Windows")

    run = CheckRun().run(_checkout(tmp_path), _runner(tmp_path, mode), "tests/test_a.py")

    assert run.report is None
    assert run.problem == message


@pytest.mark.spec063_AC9
def test_a_test_file_that_runs_too_long_is_stopped(tmp_path: Path) -> None:
    """One file that runs past its time is stopped and says so."""
    check = CheckRun(file_seconds=1)

    run = check.run(_checkout(tmp_path), _runner(tmp_path, "sleep"), "tests/test_a.py")

    assert not run.passed
    assert run.report is None
    assert run.problem == "The test run was stopped after 1 second."


@pytest.mark.spec063_AC9
def test_a_check_has_a_time_limit_for_all_its_files(tmp_path: Path) -> None:
    """A check whose time is used up runs no further file."""
    check = CheckRun(check_seconds=0)

    run = check.run(_checkout(tmp_path), _runner(tmp_path, "look"), "tests/test_a.py")

    assert not run.passed
    assert run.problem == "The test run was stopped after 0 seconds in all."


@pytest.mark.spec063_AC9
def test_the_limits_are_those_of_the_spec() -> None:
    """One file gets 10 minutes and one check 25."""
    assert FILE_SECONDS == 10 * 60
    assert CHECK_SECONDS == 25 * 60


@pytest.mark.spec063_AC3
def test_a_bad_report_late_in_a_check_is_not_called_a_time_stop(tmp_path: Path) -> None:
    """Near the end of a check, a bad report is still named as a bad report."""
    check = CheckRun(check_seconds=300)

    run = check.run(_checkout(tmp_path), _runner(tmp_path, "big"), "tests/test_a.py")

    assert run.problem == "The test report was not read: it is larger than 10 MB."


@pytest.mark.spec063_AC9
def test_the_files_of_a_check_share_its_time(tmp_path: Path) -> None:
    """The second file gets only the time the first one left."""
    checkout = _checkout(tmp_path)
    check = CheckRun(check_seconds=6)
    started = time.monotonic()

    first = check.run(checkout, _runner(tmp_path, "nap"), "tests/test_a.py")
    second = check.run(checkout, _runner(tmp_path, "sleep"), "tests/test_a.py")

    assert not first.problem
    assert second.problem == "The test run was stopped after 6 seconds in all."
    assert time.monotonic() - started < 8.5


@pytest.mark.spec063_AC9
@pytest.mark.skipif(sys.platform == "win32", reason="asks about a process the Linux way")
def test_what_a_stopped_test_started_is_stopped_too(tmp_path: Path) -> None:
    """Programs a stopped test started are stopped with it."""
    checkout = _checkout(tmp_path)

    CheckRun(file_seconds=2).run(checkout, _runner(tmp_path, "child"), "tests/test_a.py")

    child = int((tmp_path / "child.pid").read_text(encoding="utf-8"))
    assert not _alive(child)


def _alive(pid: int) -> bool:
    """Whether the process is still running after a short wait. An ended one no parent has read
    yet counts as ended."""
    for _ in range(50):
        try:
            state = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rsplit(") ", 1)[1][0]
        except FileNotFoundError:
            return False
        if state == "Z":
            return False
        time.sleep(0.1)
    return True


@pytest.mark.spec063_AC1
def test_every_home_folder_setting_points_to_the_empty_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """All settings that name a home folder name the empty one."""
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(tmp_path / "owner"))

    run = CheckRun().run(_checkout(tmp_path), _runner(tmp_path, "homes"), "tests/test_a.py")

    assert run.report is not None
    homes = json.loads(run.report)
    assert len(set(homes)) == 1
    assert homes[0] != str(tmp_path / "owner")


@pytest.mark.spec063_AC9
def test_an_interrupted_run_is_stopped_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ctrl-C stops the test that was running."""
    wait = subprocess.Popen.wait
    started: list[subprocess.Popen[bytes]] = []

    def interrupted(process: "subprocess.Popen[bytes]", timeout: float | None = None) -> int:
        """Acts as if the person pressed Ctrl-C while the harness waited the first time."""
        if not started:
            started.append(process)
            raise KeyboardInterrupt
        return wait(process, timeout)

    monkeypatch.setattr(subprocess.Popen, "wait", interrupted)

    with pytest.raises(KeyboardInterrupt):
        CheckRun().run(_checkout(tmp_path), _runner(tmp_path, "sleep"), "tests/test_a.py")

    assert started[0].poll() is not None


@pytest.mark.spec063_AC9
@pytest.mark.skipif(sys.platform == "win32", reason="asks about a process the Linux way")
def test_what_a_finished_test_left_running_is_stopped(tmp_path: Path) -> None:
    """A test that passes and leaves a program behind does not keep it running."""
    CheckRun().run(_checkout(tmp_path), _runner(tmp_path, "leave"), "tests/test_a.py")

    child = int((tmp_path / "child.pid").read_text(encoding="utf-8"))
    assert not _alive(child)


@pytest.mark.spec063_AC9
@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such signal")
def test_a_harness_told_to_end_stops_its_test(tmp_path: Path) -> None:
    """When something ends the harness, the test it started ends with it."""
    checkout = _checkout(tmp_path)
    runner = _runner(tmp_path, "child")
    program = (
        "from pathlib import Path\n"
        "from vidhi.core.project import Runner\n"
        "from vidhi.services.test_runner import CheckRun\n"
        f"runner = Runner('tests/', '.', {runner.command!r}, ())\n"
        f"CheckRun().run(Path({str(checkout)!r}), runner, 'tests/test_a.py')\n"
    )
    harness = subprocess.Popen([sys.executable, "-c", program])
    note = tmp_path / "child.pid"
    for _ in range(100):
        if note.exists() and note.read_text(encoding="utf-8"):
            break
        time.sleep(0.1)

    harness.send_signal(signal.SIGTERM)
    harness.wait(timeout=20)

    assert not _alive(int(note.read_text(encoding="utf-8")))


@pytest.mark.spec063_AC9
@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such signal")
def test_a_signal_the_harness_was_told_to_ignore_stays_ignored(tmp_path: Path) -> None:
    """A harness started with nohup keeps running when the terminal closes."""
    before = signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        run = CheckRun()
        runner = _runner(tmp_path, "nap")
        timer = threading.Timer(1, os.kill, (os.getpid(), signal.SIGHUP))
        timer.start()

        result = run.run(_checkout(tmp_path), runner, "tests/test_a.py")

        assert result.passed
    finally:
        signal.signal(signal.SIGHUP, before)
