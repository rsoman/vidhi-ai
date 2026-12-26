"""Test runs in real containers: what a test can reach there, and how the run can end."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import pytest

from vidhi.adapters import docker
from vidhi.core.project import Runner, load_project, parse_project
from vidhi.core.test_runs import (
    INSTALL_FAILED,
    NOT_A_FILE,
    NOT_RUN,
    OUT_OF_MEMORY,
    TOO_LARGE,
)
from vidhi.services.fix_loop import check_regression
from vidhi.services.red_check import red_check
from vidhi.services.test_runner import CheckRun

# On the project's own CI these must run, so a missing Docker fails there instead of skipping.
pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or (not os.environ.get("CI") and not docker.available()),
    reason="needs Docker",
)
IMAGE = "python:3.12"
NO_GIT_IMAGE = "python:3.12-slim"

PROBE = """
import json, os, socket, subprocess, sys, time
from pathlib import Path

def reaches(address):
    try:
        socket.create_connection(address, timeout=3).close()
        return True
    except OSError:
        return False

mode, report = sys.argv[1], Path(sys.argv[2])
if mode == "look":
    started = []
    try:
        for _ in range(600):
            started.append(subprocess.Popen(["sleep", "20"]))
    except OSError:
        pass
    count = len(started)
    for child in started:
        child.kill()
        child.wait()
    seen = {
        "env": sorted(os.environ),
        "home": os.listdir(os.environ["HOME"]),
        "uid": os.getuid(),
        "network": reaches(("1.1.1.1", 443)),
        "docker": Path("/var/run/docker.sock").exists(),
        "marker": Path(Path("marker-path").read_text()).exists(),
        "harness": subprocess.run(
            "cat /proc/*/environ 2>/dev/null", shell=True, capture_output=True
        ).stdout.decode(errors="replace"),
        "commits": subprocess.run(
            ["git", "log", "--oneline"], capture_output=True, text=True
        ).stdout.count("\\n"),
        "processes": count,
    }
    report.write_text(json.dumps(seen))
if mode == "link":
    report.symlink_to("/etc/hostname")
if mode == "large":
    report.write_bytes(b"x" * (10 * 1024 * 1024 + 1))
if mode == "memory":
    held = bytearray(400 * 1024 * 1024)
if mode == "sleep":
    time.sleep(60)
if mode == "installed":
    report.write_text(Path("installs").read_text())
"""


def _repo(folder: Path, files: dict[str, str] | None = None) -> Path:
    """A git repository with a probe script and one test file, all committed."""
    contents = {"tests/test_a.py": "", "probe.py": PROBE} | (files or {})
    for name, text in contents.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(folder, "init", "-q")
    _commit(folder, "start")
    return folder


def _git(repo: Path, *args: str) -> None:
    """Run one git command in the repository."""
    who = ["-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "-C", str(repo), *who, *args], check=True, capture_output=True)


def _commit(repo: Path, message: str) -> None:
    """Commit everything in the repository."""
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", message)


def _probe(mode: str, *, install: tuple[str, ...] = ()) -> Runner:
    """A runner whose test is the probe script doing one thing."""
    command = ("python", "probe.py", mode, "{junit}")
    return Runner("tests/", ".", command, image=IMAGE, install=install)


@pytest.fixture(autouse=True, scope="module")
def images_are_here() -> None:
    """Fetch the images first, so no time limit is spent on the download."""
    assert docker.fetch(IMAGE)
    assert docker.fetch(NO_GIT_IMAGE)


@pytest.fixture
def containers(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The names of the containers this test starts."""
    names: list[str] = []
    real = docker.run_limited

    def noted(command: list[str], **options: Any) -> int:
        """Note the name of a new container, then run the command."""
        if "--name" in command:
            names.append(command[command.index("--name") + 1])
        return real(command, **options)

    monkeypatch.setattr(docker, "run_limited", noted)
    return names


def _volumes() -> set[str]:
    """The volumes made for test runs that are still there."""
    command = ["docker", "volume", "ls", "--quiet", "--filter", "name=vidhi-test-"]
    return set(subprocess.run(command, capture_output=True, check=True, text=True).stdout.split())


def _existing(names: list[str]) -> list[str]:
    """Which of these containers are still there."""
    command = ["docker", "ps", "-a", "--format", "{{.Names}}"]
    listed = subprocess.run(command, capture_output=True, check=True, text=True)
    return [name for name in names if name in listed.stdout.split()]


@pytest.fixture(autouse=True)
def in_containers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run tests the way GitHub does."""
    monkeypatch.setenv("VIDHI_ISOLATE", "1")


@pytest.mark.spec063_AC2
@pytest.mark.spec063_AC3
@pytest.mark.spec063_AC12
def test_a_test_in_a_container_reaches_no_key_no_network_and_no_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, containers: list[str]
) -> None:
    """A test sees only its own copy: no key, no network, no Docker and one commit."""
    monkeypatch.setenv("GITHUB_TOKEN", "made-up-key-1234")
    home = tmp_path / "home"
    home.mkdir()
    (home / "vidhi-marker").write_text("made-up-key-1234", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    repo = _repo(tmp_path / "repo", {"marker-path": str(home / "vidhi-marker")})
    (repo / "later.txt").write_text("x", encoding="utf-8")
    _commit(repo, "second")
    # A running program that holds the key, as the harness does.
    holder = subprocess.Popen(["sleep", "60"], env={"MADE_UP": "made-up-key-1234"})

    try:
        with CheckRun() as check:
            run = check.run(repo, _probe("look"), "tests/test_a.py")
    finally:
        holder.kill()
        holder.wait()

    assert run.passed, run.problem
    assert run.report
    seen = json.loads(run.report)
    assert "GITHUB_TOKEN" not in seen["env"]
    assert "made-up-key-1234" not in seen["harness"]
    assert seen["home"] == []
    assert seen["uid"] != 0
    assert seen["network"] is False
    assert seen["docker"] is False
    assert seen["commits"] == 1
    assert seen["marker"] is False
    assert seen["processes"] < 512
    assert containers
    assert not _existing(containers)


@pytest.mark.spec063_AC3
@pytest.mark.parametrize(("mode", "said"), [("link", NOT_A_FILE), ("large", TOO_LARGE)])
def test_a_report_from_a_container_is_checked_before_it_is_read(
    tmp_path: Path, mode: str, said: str
) -> None:
    """A link or a very large file in the report's place is refused."""
    with CheckRun() as check:
        run = check.run(_repo(tmp_path), _probe(mode), "tests/test_a.py")

    assert run.problem == said


@pytest.mark.spec063_AC9
def test_a_test_that_needs_too_much_memory_is_reported_as_that(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Running out of memory is not a failing test."""
    monkeypatch.setattr(docker, "MEMORY", "64m")

    with CheckRun() as check:
        run = check.run(_repo(tmp_path), _probe("memory"), "tests/test_a.py")

    assert (run.passed, run.problem) == (False, OUT_OF_MEMORY)


@pytest.mark.spec063_AC9
def test_a_container_that_runs_too_long_is_ended(tmp_path: Path, containers: list[str]) -> None:
    """A test past its time is stopped, and its container removed."""
    with CheckRun(file_seconds=5) as check:
        run = check.run(_repo(tmp_path), _probe("sleep"), "tests/test_a.py")

    assert run.problem == "The test run was stopped after 5 seconds."
    assert containers
    assert not _existing(containers)


@pytest.mark.spec063_AC4
def test_what_tests_need_is_installed_once_per_kind_and_again_next_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two files of one kind share one install, with no key, and the next check installs again."""
    monkeypatch.setenv("GITHUB_TOKEN", "made-up-key-1234")
    repo = _repo(tmp_path, {"tests/test_b.py": ""})
    add = "import os; open('installs', 'a').write('GITHUB_TOKEN' in os.environ and 'key ' or 'i ')"
    runner = _probe("installed", install=("python", "-c", add))

    for _ in range(2):
        with CheckRun() as check:
            first = check.run(repo, runner, "tests/test_a.py")
            second = check.run(repo, runner, "tests/test_b.py")
        assert (first.report, second.report) == ("i ", "i ")


@pytest.mark.spec063_AC8
def test_a_failing_install_gives_no_verdict(tmp_path: Path) -> None:
    """A check whose install fails says so and runs no test."""
    runner = _probe("look", install=("false",))

    with CheckRun() as check:
        run = check.run(_repo(tmp_path), runner, "tests/test_a.py")

    assert (run.passed, run.report, run.problem) == (False, None, INSTALL_FAILED)


@pytest.mark.spec063_AC8
def test_docker_itself_tells_which_images_will_do(monkeypatch: pytest.MonkeyPatch) -> None:
    """An image without git, an unknown digest and an unreachable docker are each noticed."""
    assert docker.available()
    assert docker.has_git(IMAGE)
    assert not docker.has_git(NO_GIT_IMAGE)
    assert not docker.fetch("python@sha256:" + "0" * 64)
    monkeypatch.setenv("DOCKER_HOST", "unix:///no/such/docker.sock")
    assert not docker.available()


@pytest.mark.spec063_AC8
@pytest.mark.parametrize("install", [(), ("true",)])
def test_a_command_that_cannot_start_is_not_a_failing_test(
    tmp_path: Path, install: tuple[str, ...]
) -> None:
    """A test command missing from the image gives no verdict."""
    runner = Runner("tests/", ".", ("no-such-tool",), image=IMAGE, install=install)

    with CheckRun() as check:
        run = check.run(_repo(tmp_path), runner, "tests/test_a.py")

    assert (run.passed, run.report, run.problem) == (False, None, NOT_RUN)


@pytest.mark.spec063_AC9
@pytest.mark.parametrize(
    ("install", "said"),
    [
        (("sleep", "60"), "The test run was stopped after 5 seconds."),
        (("python", "-c", "bytearray(400 * 1024 * 1024)"), OUT_OF_MEMORY),
    ],
)
def test_an_install_past_its_limits_is_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, install: tuple[str, ...], said: str
) -> None:
    """Installing has a time limit of its own and the same memory limit."""
    monkeypatch.setattr(docker, "MEMORY", "64m")
    monkeypatch.setattr("vidhi.services.test_runner.INSTALL_SECONDS", 5)

    with CheckRun() as check:
        run = check.run(_repo(tmp_path), _probe("look", install=install), "tests/test_a.py")

    assert run.problem == said


@pytest.mark.spec063_AC9
def test_installing_takes_time_from_the_whole_check(tmp_path: Path) -> None:
    """A check whose time the install used up runs no test."""
    runner = _probe("sleep", install=("sleep", "60"))

    with CheckRun(check_seconds=4) as check:
        run = check.run(_repo(tmp_path), runner, "tests/test_a.py")

    assert run.problem == "The test run was stopped after 4 seconds in all."


@pytest.mark.spec063_AC3
def test_a_check_leaves_no_folder_behind(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The copies, homes and reports are removed with the check."""
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    repo = _repo(tmp_path / "repo")
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))

    with CheckRun() as check:
        check.run(repo, _probe("link"), "tests/test_a.py")

    assert not list(temporary.iterdir())


@pytest.mark.spec063_AC3
def test_copying_the_code_runs_no_git_hook(tmp_path: Path) -> None:
    """A hook in the project never runs on this machine while the copy is made."""
    repo = _repo(tmp_path / "repo")
    ran = tmp_path / "ran"
    hooks = repo / "hooks"
    hooks.mkdir()
    for name in ("post-index-change", "post-checkout"):
        (hooks / name).write_text(f"#!/bin/sh\ntouch {ran}\n", encoding="utf-8")
        (hooks / name).chmod(0o755)
    _git(repo, "config", "core.hooksPath", str(hooks))

    with CheckRun() as check:
        check.run(repo, _probe("link"), "tests/test_a.py")

    assert not ran.exists()


@pytest.mark.spec063_AC3
def test_a_test_file_that_is_a_link_is_not_copied(tmp_path: Path) -> None:
    """A link in the test file's place never makes the harness write through it."""
    repo = _repo(tmp_path / "repo")
    outside = tmp_path / "outside"
    outside.write_text("secret", encoding="utf-8")
    (repo / "tests" / "test_a.py").unlink()
    (repo / "tests" / "test_a.py").symlink_to(outside)

    with CheckRun() as check:
        run = check.run(repo, _probe("look"), "tests/test_a.py")

    assert run.problem == (
        "tests/test_a.py is not an ordinary file inside the repository, so it was not run."
    )


SETTINGS = """
[project]
id = "demo"
repository = "acme/demo"
owner_variable = "DEMO_OWNER"
model = "sonnet"
[paths]
tests = ["tests/"]
[roles.engineer]
write = ["src/"]
[tests]
image = "{image}"
[[runners]]
prefix = "tests/"
cwd = "."
command = ["python", "run.py", "{{path}}"]
junit = ["{{junit}}"]
"""
# Runs one test file and writes a report with one failure or none.
RUN = """
import sys
from pathlib import Path
path, report = sys.argv[1], Path(sys.argv[2])
try:
    exec(Path(path).read_text())
except AssertionError:
    report.write_text('<testsuite><testcase name="t"><failure type="AssertionError"/>'
                      "</testcase></testsuite>")
    sys.exit(1)
report.write_text('<testsuite><testcase name="t"/></testsuite>')
"""


class _DefaultBranch:
    """Stands in for GitHub: gives the settings file of the default branch."""

    def __init__(self, text: str):
        """Hold the text to give."""
        self.text = text

    def get_text(self, address: str) -> str:
        """The settings file."""
        return self.text


@pytest.fixture
def default_branch(monkeypatch: pytest.MonkeyPatch) -> _DefaultBranch:
    """The default branch names a real image."""
    branch = _DefaultBranch(SETTINGS.format(image=IMAGE))
    monkeypatch.setattr(
        "vidhi.services.test_settings.client_for", lambda project: branch, raising=True
    )
    return branch


@pytest.mark.spec063_AC5
def test_the_red_check_and_fix_proof_run_in_the_default_branchs_image(
    tmp_path: Path, default_branch: _DefaultBranch
) -> None:
    """A change to the settings on a branch has no effect on how its tests run."""
    changed = SETTINGS.format(image="no-such-image").replace("run.py", "no-such.py")
    repo = _repo(tmp_path, {".harness/project.toml": changed, "run.py": RUN, "value.py": "V = 1\n"})
    _git(repo, "branch", "base")
    test = "import sys; sys.path.insert(0, '.')\nfrom value import V\nassert V == 2\n"
    (repo / "tests" / "test_value.py").write_text(test, encoding="utf-8")
    _commit(repo, "a new test")
    project = load_project(repo)

    red = red_check(repo, project, base="base")
    (repo / "value.py").write_text("V = 2\n", encoding="utf-8")
    _commit(repo, "the fix")
    proof = check_regression(repo, project, fix_sha="HEAD", test_path="tests/test_value.py")

    assert red.passed, red.problems
    assert proof.passed, proof.message


@pytest.mark.spec063_AC3
def test_a_fix_proof_adds_the_new_test_to_the_commit_before_the_fix(
    tmp_path: Path, default_branch: _DefaultBranch
) -> None:
    """A test and its fix in one commit are still proved."""
    repo = _repo(tmp_path, {"run.py": RUN, "value.py": "V = 1\n"})
    test = "import sys; sys.path.insert(0, '.')\nfrom value import V\nassert V == 2\n"
    (repo / "tests" / "test_value.py").write_text(test, encoding="utf-8")
    (repo / "value.py").write_text("V = 2\n", encoding="utf-8")
    _commit(repo, "the fix with its test")
    project = parse_project(SETTINGS.format(image=IMAGE), repo)

    proof = check_regression(repo, project, fix_sha="HEAD", test_path="tests/test_value.py")

    assert proof.passed, proof.message


@pytest.mark.spec063_AC3
def test_a_test_that_passes_without_the_fix_proves_nothing(
    tmp_path: Path, default_branch: _DefaultBranch
) -> None:
    """The new test really is run on the commit before the fix."""
    repo = _repo(tmp_path, {"run.py": RUN, "value.py": "V = 1\n"})
    (repo / "tests" / "test_value.py").write_text("assert True\n", encoding="utf-8")
    (repo / "value.py").write_text("V = 2\n", encoding="utf-8")
    _commit(repo, "a fix with a test that proves nothing")
    project = parse_project(SETTINGS.format(image=IMAGE), repo)

    proof = check_regression(repo, project, fix_sha="HEAD", test_path="tests/test_value.py")

    assert proof.message == "tests/test_value.py passed before the fix, so it proves nothing"


@pytest.mark.spec063_AC3
def test_what_one_test_file_writes_is_not_there_for_the_next(tmp_path: Path) -> None:
    """Each file gets the code as installed, whatever an earlier file did to it."""
    look = (
        "import pathlib, sys; value = pathlib.Path('value'); "
        "sys.stdout.write(value.read_text()); "
        "pathlib.Path(sys.argv[1]).write_text(value.read_text()); value.write_text('changed')"
    )
    repo = _repo(tmp_path, {"tests/test_b.py": "", "value": "original"})
    runner = Runner("tests/", ".", ("python", "-c", look), ("{junit}",), image=IMAGE)

    with CheckRun() as check:
        first = check.run(repo, runner, "tests/test_a.py")
        second = check.run(repo, runner, "tests/test_b.py")

    assert (first.report, second.report) == ("original", "original")


# Ways a test could try to leave something behind for the next one.
SPOIL = """
import os, sys
from pathlib import Path
seen = Path("value").read_text() + "".join(sorted(os.listdir(".")))
Path(sys.argv[1]).write_text(seen)
os.rename("real", "was"); os.rename("fake", "real")
os.mkdir("locked"); Path("locked/inside").write_text("x"); os.chmod("locked", 0)
Path("conftest.py").write_text("x")
os.remove("value"); os.chmod(".", 0o500)
"""


@pytest.mark.spec063_AC3
def test_nothing_a_test_does_to_the_folder_reaches_the_next(tmp_path: Path) -> None:
    """Renames, locked folders and removed files are all gone for the next file."""
    files = {"tests/test_b.py": "", "value": "1", "real/a": "", "fake/b": "", "spoil.py": SPOIL}
    repo = _repo(tmp_path, files)
    runner = Runner("tests/", ".", ("python", "spoil.py"), ("{junit}",), image=IMAGE)
    before = _volumes()

    with CheckRun() as check:
        first = check.run(repo, runner, "tests/test_a.py")
        second = check.run(repo, runner, "tests/test_b.py")

    # Both ran to the end: every step of spoiling the folder worked.
    assert first.passed and second.passed, first.problem or second.problem
    assert first.report == second.report
    assert _volumes() == before


def _ran(tmp_path: Path, *command: str) -> tuple[docker.Ran, float]:
    """Run one command in a container, giving how it ended and how long it took."""
    user = f"{os.getuid()}:{os.getgid()}"
    box = docker.Box(IMAGE, command, ((tmp_path, "/work"),), "/work", "/work", user)
    started = time.monotonic()
    ran = docker.run(box, 60)
    return ran, time.monotonic() - started


@pytest.mark.spec063_AC9
def test_a_killed_command_keeps_its_container_a_moment(tmp_path: Path) -> None:
    """Docker can miss the reason for a kill when the container ends at once."""
    ran, took = _ran(tmp_path, "python", "-c", "import os; os.kill(os.getpid(), 9)")

    assert ran == docker.Ran(137)
    assert took >= 1


@pytest.mark.spec063_AC9
@pytest.mark.parametrize("code", [0, 1, 3])
def test_a_command_in_a_container_keeps_its_words_and_exit_code(tmp_path: Path, code: int) -> None:
    """Running through the shell changes nothing the command is given or gives back."""
    script = "import sys; open('said', 'w').write(repr(sys.argv[1:])); sys.exit(int(sys.argv[1]))"
    words = (str(code), "two words", "$HOME", "*", "")

    ran, _ = _ran(tmp_path, "python", "-c", script, *words)

    assert ran == docker.Ran(code)
    assert (tmp_path / "said").read_text() == repr(list(words))
