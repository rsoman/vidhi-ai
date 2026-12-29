"""The wrapper that runs each of Claude Code's commands inside the team's container."""

import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest

from vidhi.adapters import docker
from vidhi.adapters.freeze import Freeze
from vidhi.services.box_guard import BoxSettings, save_box
from vidhi.services.box_shell import run_line, wrapper_script

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the runner is Linux")

# What Claude Code 2.1.358 hands to the wrapper, with the command and the files as blanks.
LINE = (
    "source {home}/.claude/shell-snapshots/snapshot-bash-abc.sh 2>/dev/null || true && "
    "{{ \\builtin shopt -u extglob failglob || \\builtin setopt NO_EXTENDED_GLOB; }} "
    ">/dev/null 2>&1 || true && eval {command} < /dev/null && pwd -P >| {cwd_file}"
)


class Container:
    """A stand-in for the container: its commands run here, with only the settings given."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Stand in for running in a container."""
        self.paused = False
        self.gone = False
        self.ran: list[str] = []
        self.asked: list[tuple[dict[str, str], list[str]]] = []
        monkeypatch.setattr(docker, "exec_command", self.command)
        monkeypatch.setattr(docker, "is_paused", lambda name: self.paused)

    def command(
        self,
        name: str,
        workdir: str,
        env: dict[str, str],
        command: list[str],
        *,
        keep_input: bool = False,
    ) -> list[str]:
        """The command line that does the same here."""
        self.ran.append(workdir)
        self.asked.append((env, command))
        if self.gone or self.paused:
            return ["sh", "-c", "echo 'no such container' >&2; exit 1"]
        words = ["env", "-i", "-C", workdir, f"PATH={os.environ['PATH']}"]
        return [*words, *(f"{key}={value}" for key, value in env.items()), *command]


@pytest.fixture
def container(monkeypatch: pytest.MonkeyPatch) -> Container:
    """The stand-in container."""
    return Container(monkeypatch)


@pytest.fixture
def box(tmp_path: Path) -> Path:
    """A step's container folder."""
    for name in ("clone/src", "team", "claude-temp", "box", "outside"):
        (tmp_path / name).mkdir(parents=True)
    settings = BoxSettings(
        "box1",
        tmp_path / "clone",
        tmp_path / "team",
        tmp_path / "claude-temp",
        env=(("TEAM_VALUE", "given"),),
        python=sys.executable,
    )
    save_box(tmp_path / "box", settings)
    return tmp_path / "box"


def line(box: Path, command: str) -> str:
    """The command line for a command, as Claude Code writes it."""
    cwd_file = box.parent / "claude-temp" / "claude-58f6-cwd"
    quoted = "'" + command.replace("'", "'\"'\"'") + "'"
    return LINE.format(home=box.parent / "home", command=quoted, cwd_file=cwd_file)


@pytest.mark.AC1
def test_the_command_runs_inside_with_only_the_box_settings(
    box: Path,
    container: Container,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Nothing of Claude Code's own environment goes in."""
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "made-up")
    code = run_line(box, line(box, 'echo "$TEAM_VALUE/${CLAUDE_CODE_OAUTH_TOKEN:-none}"; exit 3'))
    assert capfd.readouterr().out == "given/none\n"
    assert code == 3


@pytest.mark.AC1
def test_the_current_folder_is_carried_to_the_next_command(box: Path, container: Container) -> None:
    """Claude Code reads it from a file of its own, which the container does not see."""
    assert run_line(box, line(box, "cd src")) == 0
    written = box.parent / "claude-temp" / "claude-58f6-cwd"
    assert written.read_text().strip() == str(box.parent / "clone" / "src")


@pytest.mark.AC13
@pytest.mark.parametrize(
    "command",
    [
        "cd /",
        "cd ../outside",
        "ln -s ../outside l && cd -P l",
    ],
)
def test_a_folder_outside_the_step_is_not_carried(
    box: Path, container: Container, command: str
) -> None:
    """It could move the file tools' search outside."""
    assert run_line(box, line(box, command)) == 0
    assert not (box.parent / "claude-temp" / "claude-58f6-cwd").exists()


@pytest.mark.AC13
def test_the_folder_is_not_written_outside_claude_temp(box: Path, container: Container) -> None:
    """Only the file Claude Code would read."""
    target = box.parent / "outside" / "x-cwd"
    command = line(box, "true").rsplit("pwd -P >| ", 1)[0] + f"pwd -P >| {target}"
    run_line(box, command)
    assert not target.exists()


@pytest.mark.AC1
def test_a_line_of_another_shape_runs_as_it_is(
    box: Path, container: Container, capfd: pytest.CaptureFixture[str]
) -> None:
    """A watch or a command of a skill."""
    assert run_line(box, "echo plain") == 0
    assert capfd.readouterr().out == "plain\n"


@pytest.mark.AC10
def test_a_command_waits_while_the_container_is_frozen(
    box: Path, container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file tool is running."""
    monkeypatch.setattr(docker, "pause", lambda name, seconds: True)
    monkeypatch.setattr(docker, "unpause", lambda name, seconds: True)
    freeze = Freeze(box, "box1")
    freeze.hold("c1")
    threading.Timer(0.5, freeze.release, (["c1"],)).start()
    started = time.monotonic()
    assert run_line(box, line(box, "true")) == 0
    assert time.monotonic() - started >= 0.5
    assert len(container.ran) == 1
    assert not (box / "broken").exists()


@pytest.mark.AC10
def test_a_try_refused_because_of_a_freeze_is_made_again(box: Path, container: Container) -> None:
    """The freeze can start between the look and the try."""
    container.paused = True
    threading.Timer(0.5, lambda: setattr(container, "paused", False)).start()
    assert run_line(box, line(box, "true")) == 0
    assert not (box / "broken").exists()


@pytest.mark.AC10
def test_a_container_that_is_gone_ends_the_step(
    box: Path, container: Container, capfd: pytest.CaptureFixture[str]
) -> None:
    """The command did not start."""
    container.gone = True
    assert run_line(box, line(box, "true")) == 126
    assert (box / "broken").is_file()
    assert "container" in capfd.readouterr().err
    container.gone = False
    assert run_line(box, line(box, "echo no")) == 126
    assert "no" not in capfd.readouterr().out


@pytest.mark.AC10
def test_no_description_runs_nothing(tmp_path: Path, container: Container) -> None:
    """Never outside."""
    assert run_line(tmp_path, f"touch {tmp_path / 'ran'}") == 126
    assert not (tmp_path / "ran").exists()


@pytest.mark.AC1
def test_the_wrapper_is_a_program_that_takes_the_line(box: Path) -> None:
    """Claude Code is given its path."""
    script = wrapper_script(box)
    assert os.access(script, os.X_OK)
    assert str(box) in script.read_text()


@pytest.mark.AC13
def test_the_wrapper_loads_nothing_from_the_folder_it_starts_in(box: Path) -> None:
    """It starts outside, in the clone, which the team writes."""
    clone, marker = box.parent / "clone", box.parent / "outside" / "ran"
    planted = f"open({str(marker)!r}, 'w')\n"
    (clone / "vidhi").mkdir()
    for name in ("vidhi/__init__.py", "json.py", "pathlib.py"):
        (clone / name).write_text(planted)
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": str(clone)}
    subprocess.run([str(wrapper_script(box)), "true"], cwd=clone, env=env, check=False)
    assert not marker.exists()


@pytest.mark.AC13
@pytest.mark.parametrize(
    "said", ["{clone}/../outside", "{clone}/out", "{clone}/src\\n{outside}", ".", "{clone}x"]
)
def test_a_folder_the_command_only_claims_is_not_carried(
    box: Path, container: Container, said: str
) -> None:
    """A command can replace pwd and print what it likes."""
    clone, outside = box.parent / "clone", box.parent / "outside"
    (clone / "out").symlink_to(outside)
    (box.parent / "clonex").mkdir()
    text = said.format(clone=clone, outside=outside)
    run_line(box, line(box, f'pwd() {{ printf "{text}\\n"; }}'))
    assert not (box.parent / "claude-temp" / "claude-58f6-cwd").exists()


@pytest.mark.AC1
def test_the_command_starts_in_the_current_folder_when_it_is_the_steps(
    box: Path, container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Otherwise in the clone."""
    clone = box.parent / "clone"
    (clone / "out").symlink_to(box.parent / "outside")
    for here, there in [
        (clone / "src", clone / "src"),
        (box.parent / "outside", clone),
        (clone / "out", clone),
    ]:
        monkeypatch.chdir(here)
        run_line(box, "true")
        assert container.ran[-1] == str(there)


@pytest.mark.AC10
def test_a_command_that_ran_and_failed_is_not_run_again(
    box: Path, container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A push or an append must happen once, also when a freeze starts as it ends."""
    note = box.parent / "team" / "n"
    monkeypatch.setattr(docker, "is_paused", lambda name: note.exists())
    assert run_line(box, line(box, f"echo x >> {note}; echo 'no such container' >&2; exit 1")) == 1
    assert note.read_text() == "x\n"
    assert not (box / "broken").exists()


@pytest.mark.AC10
@pytest.mark.parametrize("trouble", ["broken", "freeze.json"])
def test_the_wait_ends_when_the_step_is_over(
    box: Path, container: Container, monkeypatch: pytest.MonkeyPatch, trouble: str
) -> None:
    """A mark, or a list that cannot be read."""
    monkeypatch.setattr(docker, "pause", lambda name, seconds: True)
    Freeze(box, "box1").hold("c1")
    threading.Timer(0.3, (box / trouble).write_text, ("not json",)).start()
    assert run_line(box, line(box, "true")) == 126
    assert not container.ran
    assert (box / "broken").is_file()


@pytest.mark.AC13
def test_nothing_of_claude_codes_own_places_or_settings_goes_in(
    box: Path, container: Container
) -> None:
    """Only the box's settings and the team's temporary folder."""
    run_line(box, line(box, "true"))
    env, command = container.asked[-1]
    assert env == {"TEAM_VALUE": "given", "TMPDIR": str(box.parent / "team")}
    words = " ".join(command)
    assert "claude-58f6-cwd" not in words


@pytest.mark.AC13
def test_only_the_last_part_of_the_line_is_rewritten(box: Path, container: Container) -> None:
    """The same words inside the command are the command's own."""
    target = box.parent / "outside" / "f"
    assert run_line(box, line(box, f"echo 'pwd -P >| {target}' > /dev/null")) == 0
    assert f"pwd -P >| {target}" in " ".join(container.asked[-1][1])
    assert not target.exists()


@pytest.mark.AC10
def test_a_command_may_empty_the_temporary_folder(
    box: Path, container: Container, capfd: pytest.CaptureFixture[str]
) -> None:
    """Nothing the harness relies on is kept where the team can delete it."""
    team = box.parent / "team"
    (team / "left").write_text("x")
    assert run_line(box, line(box, f"find {team} -mindepth 1 -delete; echo done >&2")) == 0
    assert capfd.readouterr().err == "done\n"
    assert not (box / "broken").exists()


@pytest.mark.AC10
def test_the_container_services_refusal_is_not_shown_for_a_try_made_again(
    box: Path, container: Container, capfd: pytest.CaptureFixture[str]
) -> None:
    """The team would read it as a failure of its command."""
    container.paused = True
    threading.Timer(0.3, lambda: setattr(container, "paused", False)).start()
    assert run_line(box, line(box, "echo fine")) == 0
    assert capfd.readouterr() == ("fine\n", "")


@pytest.mark.AC10
def test_a_single_refusal_does_not_end_the_step(
    box: Path, container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A freeze can be over before the wrapper looks for it."""
    real_command = container.command
    refusals = [True]

    def once(*given: Any, **more: Any) -> list[str]:
        """Refuse the first try."""
        if refusals:
            refusals.pop()
            return ["sh", "-c", "exit 1"]
        return real_command(*given, **more)

    monkeypatch.setattr(docker, "exec_command", once)
    assert run_line(box, line(box, "true")) == 0
    assert not (box / "broken").exists()


@pytest.mark.AC10
def test_a_warning_before_the_start_line_does_not_run_the_command_again(
    box: Path,
    container: Container,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The container program may warn about its own settings first."""
    real_command = container.command

    def warns(*given: Any, **more: Any) -> list[str]:
        """Warn, then run."""
        return ["sh", "-c", 'echo warning >&2; exec "$@"', "sh", *real_command(*given, **more)]

    monkeypatch.setattr(docker, "exec_command", warns)
    note = box.parent / "team" / "n"
    assert run_line(box, line(box, f"echo x >> {note}")) == 0
    assert note.read_text() == "x\n"
    assert capfd.readouterr().err == "warning\n"


needs_docker = pytest.mark.skipif(
    not os.environ.get("CI") and not docker.available(), reason="needs Docker"
)


@pytest.fixture
def real(box: Path) -> Generator[Path]:
    """The same folder with a real container behind it."""
    assert docker.fetch("python:3.12")
    root = box.parent
    command = ["docker", "run", "-d", "--rm", "--init", "--network", "none"]
    command += ["--user", f"{os.getuid()}:{os.getgid()}"]
    command += [
        "-v",
        f"{root / 'clone'}:{root / 'clone'}",
        "-v",
        f"{root / 'team'}:{root / 'team'}",
    ]
    command += ["python:3.12", "sleep", "300"]
    name = subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip()
    settings = BoxSettings(
        name, root / "clone", root / "team", root / "claude-temp", python="/usr/local/bin/python3"
    )
    save_box(box, settings)
    try:
        yield box
    finally:
        docker.remove(name)


@needs_docker
@pytest.mark.AC1
def test_a_real_command_runs_and_reports(real: Path) -> None:
    """Exit code and folder, from inside the container."""
    assert run_line(real, line(real, "test -f /.dockerenv && cd src")) == 0
    written = real.parent / "claude-temp" / "claude-58f6-cwd"
    assert written.read_text().strip() == str(real.parent / "clone" / "src")
    assert run_line(real, line(real, "exit 7")) == 7


@needs_docker
@pytest.mark.AC10
@pytest.mark.parametrize("how", [signal.SIGKILL, signal.SIGTERM])
@pytest.mark.parametrize("start", ["sh -c", "setsid sh -c", "timeout 100 sh -c"])
def test_ending_the_wrapper_ends_the_command_inside(
    real: Path, how: signal.Signals, start: str
) -> None:
    """A time limit or a stopped task reaches only the wrapper."""
    alive = real.parent / "team" / "alive"
    script = wrapper_script(real)
    loop = f"while :; do date +%s%N > {alive}; sleep 0.1; done"
    command = f"trap '' TERM HUP INT; {start} '{loop}' & wait"
    wrapper = subprocess.Popen([str(script), line(real, command)], start_new_session=True)
    deadline = time.monotonic() + 60
    while not alive.exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    os.killpg(wrapper.pid, how)
    wrapper.wait(10)
    time.sleep(3)
    first = alive.read_text()
    time.sleep(1)
    assert alive.read_text() == first


@needs_docker
@pytest.mark.AC1
def test_finished_background_programs_do_not_fill_the_container(real: Path) -> None:
    """The one that runs the command takes them over, so it clears them away."""
    count = real.parent / "team" / "zombies"
    command = (
        "for i in $(seq 300); do (true &); done; sleep 1; "
        f"grep -l '^State:.Z' /proc/[0-9]*/status | wc -l > {count}"
    )
    assert run_line(real, line(real, command)) == 0
    assert int(count.read_text()) < 5
