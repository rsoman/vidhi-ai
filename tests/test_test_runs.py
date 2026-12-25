"""Test runs the harness starts: no keys, an empty home folder and a time limit (spec 063)."""

import json
import sys
from pathlib import Path

import pytest

from vidhi.core.project import Runner
from vidhi.services.test_runner import CheckRun

REPORT_SCRIPT = """
import json, os, sys, time
from pathlib import Path

mode, report = sys.argv[1], Path(sys.argv[2])
if mode == "sleep":
    time.sleep(30)
if mode == "link":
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
    if mode == "link" and sys.platform == "win32":
        pytest.skip("making a link needs a special right on Windows")

    run = CheckRun().run(_checkout(tmp_path), _runner(tmp_path, mode), "tests/test_a.py")

    assert run.report is None
    assert run.problem == message


@pytest.mark.spec063_AC9
def test_a_test_file_that_runs_too_long_is_stopped(tmp_path: Path) -> None:
    check = CheckRun(file_seconds=1)

    run = check.run(_checkout(tmp_path), _runner(tmp_path, "sleep"), "tests/test_a.py")

    assert not run.passed
    assert run.report is None
    assert run.problem == "The test run was stopped after 1 second."


@pytest.mark.spec063_AC9
def test_a_check_has_a_time_limit_for_all_its_files(tmp_path: Path) -> None:
    check = CheckRun(check_seconds=0)

    run = check.run(_checkout(tmp_path), _runner(tmp_path, "look"), "tests/test_a.py")

    assert not run.passed
    assert run.problem == "The test run was stopped after 0 seconds in all."
