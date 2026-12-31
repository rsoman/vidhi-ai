"""The guided setup on the computer itself, and the one line that starts it."""

import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from vidhi.adapters.computer import this_computer
from vidhi.release import stamped_versions

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.spec077_AC9
def test_the_command_file_runs_the_computers_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Keeps uv from changing the real user's PATH.
    monkeypatch.setattr(shutil, "which", lambda _: None)
    for system, name in (("Linux", "vidhi"), ("Windows", "vidhi.cmd")):
        computer = this_computer(home=tmp_path / system, system=system)
        assert not computer.has_launcher()
        computer.write_launcher("0.4.0")
        text = (tmp_path / system / ".local" / "bin" / name).read_text("utf-8")
        assert computer.has_launcher()
        assert "0.4.0" in text and "VIDHI_VERSION" in text and "git+" not in text


@pytest.mark.spec077_AC2
def test_a_saved_value_is_read_back_and_replaced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHELL", "/bin/bash")
    monkeypatch.delenv("HARNESS_OWNER", raising=False)
    (tmp_path / ".bashrc").write_text("alias a=b\n", "utf-8")
    computer = this_computer(home=tmp_path, system="Linux")
    computer.set_variable("HARNESS_OWNER", "ann")
    computer.set_variable("HARNESS_OWNER", "ann, bo")
    assert computer.variable("HARNESS_OWNER") == "ann, bo"
    profile = (tmp_path / ".bashrc").read_text("utf-8")
    assert profile.startswith("alias a=b\n") and profile.count("HARNESS_OWNER") == 1


@pytest.mark.spec077_AC2
def test_a_value_written_with_a_variable_is_read_with_it_filled_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SHELL", "/bin/bash")
    monkeypatch.setenv("HOME", "/home/ann")
    profile = tmp_path / ".bashrc"
    profile.write_bytes(b'# caf\xe9\nexport VIDHI_AGENT_KEY_FILE="$HOME/team.pem"\n')
    computer = this_computer(home=tmp_path, system="Linux")
    assert computer.variable("VIDHI_AGENT_KEY_FILE") == "/home/ann/team.pem"
    computer.set_variable("HARNESS_OWNER", "ann")
    assert b"caf\xe9" in profile.read_bytes()


@pytest.mark.spec077_AC6
def test_a_program_that_is_not_there_has_no_version(tmp_path: Path) -> None:
    computer = this_computer(home=tmp_path)
    assert computer.version("no-such-program-here") is None
    assert not computer.succeeds(("no-such-program-here",))


@pytest.mark.spec077_AC9
def test_a_release_sets_the_version_of_the_one_line() -> None:
    stamped = {path for path, _ in stamped_versions(ROOT)}
    assert {"install.sh", "install.ps1", "docs/setup-guide.md"} <= stamped


@pytest.mark.spec077_AC11
def test_the_guide_starts_with_the_guided_setup_and_keeps_the_manual_steps() -> None:
    guide = (ROOT / "docs" / "setup-guide.md").read_text("utf-8")
    guided, manual = guide.index("## Guided setup"), guide.index("## Step 1:")
    assert guided < manual
    part = guide[guided:manual]
    assert "install.sh" in part and "install.ps1" in part
    assert "claude plugin" in part and "/vidhi:init" in part


@pytest.mark.spec077_AC1
def test_the_slash_command_runs_the_same_steps_as_the_terminal() -> None:
    skill = (ROOT / "skills" / "init" / "SKILL.md").read_text("utf-8")
    assert 'uvx --from "${CLAUDE_PLUGIN_ROOT}" init --chat' in skill
    assert "--apply" in skill and "--yes" in skill


@pytest.mark.spec077_AC9
def test_the_one_line_starts_setup_on_a_computer_without_git(tmp_path: Path) -> None:
    # A copy of the harness as GitHub would send it, so the script runs the code under test.
    listed = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z"], check=True, capture_output=True, text=True
    )
    archive = tmp_path / "vidhi.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name in filter(None, listed.stdout.split("\0")):
            tar.add(ROOT / name, arcname=f"vidhi-ai/{name}")
    windows = sys.platform == "win32"
    tools = tmp_path / "tools"
    tools.mkdir()
    if windows:
        folders = [str(Path(shutil.which(t) or t).parent) for t in ("uv", "powershell")]
        folders.append(str(Path(os.environ["SYSTEMROOT"]) / "System32"))
        command = ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "install.ps1")]
    else:
        # What any computer has: a shell and its basic programs, but no Git.
        for tool in ("uv", "uvx", "sh", "realpath", "dirname"):
            (tools / tool).symlink_to(shutil.which(tool) or tool)
        folders = [str(tools)]
        command = ["sh", str(ROOT / "install.sh")]
    project = tmp_path / "project"
    project.mkdir()
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("HARNESS_")},
        "PATH": os.pathsep.join(folders),
        "HOME": str(tmp_path),
        "UV_CACHE_DIR": subprocess.run(
            ["uv", "cache", "dir"], check=True, capture_output=True, text=True
        ).stdout.strip(),
        "UV_PYTHON": sys.executable,
        "VIDHI_ARCHIVE": archive.as_uri(),
    }
    result = subprocess.run(
        command,
        cwd=project,
        env=env,
        input="n\n",
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
        start_new_session=not windows,
    )
    assert "Stopped. Done: nothing yet." in result.stdout, result.stdout + result.stderr
