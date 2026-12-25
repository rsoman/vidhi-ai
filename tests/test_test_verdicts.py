"""A run in a container that did not really run the test is never counted as a failing test."""

import os
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from vidhi.adapters import docker
from vidhi.core.project import Runner
from vidhi.core.test_runs import NO_CONTAINERS, NOT_A_TEST_FILE, NOT_COPIED, NOT_RUN
from vidhi.services.container_runs import ContainerRuns

RUNNER = Runner("tests/", ".", ("pytest", "{path}"), ("--junitxml={junit}",), image="python:3.12")


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout with one test file, copied without git."""
    folder = tmp_path / "checkout"
    (folder / "tests").mkdir(parents=True)
    (folder / "tests" / "test_a.py").write_text("", encoding="utf-8")
    monkeypatch.setattr("vidhi.services.container_runs.export_commit", lambda *args: None)
    return folder


def _docker(
    monkeypatch: pytest.MonkeyPatch, *codes: int, available: bool = True
) -> list[docker.Box]:
    """Stand in for docker: end each container with the next code, and note what was started."""
    boxes: list[docker.Box] = []
    left = list(codes)

    def run(box: docker.Box, seconds: int) -> docker.Ran:
        """Note the container and give the next exit code."""
        boxes.append(box)
        return docker.Ran(left.pop(0))

    monkeypatch.setattr(docker, "run", run)
    monkeypatch.setattr(docker, "available", lambda: available)
    return boxes


def _run(checkout: Path, runner: Runner = RUNNER) -> tuple[str, bool]:
    """Prepare and run the test file, and return the problem and whether it passed."""
    runs = ContainerRuns("")
    try:
        problem = runs.prepare(checkout, runner, seconds=60)
        result = problem or runs.run_file(checkout, runner, "tests/test_a.py", seconds=60)
    finally:
        runs.close()
    return result.problem, result.passed


@pytest.mark.spec063_AC8
@pytest.mark.parametrize("code", [1, 137, 143])
def test_a_failure_with_no_report_is_not_a_failing_test(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """A test tool that writes reports and wrote none did not judge the test."""
    _docker(monkeypatch, 0, code)

    assert _run(checkout) == (NOT_RUN, False)


@pytest.mark.spec063_AC8
def test_a_run_docker_ended_is_not_a_failing_test(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no report to ask for, an exit that means the run was killed still gives no verdict."""
    _docker(monkeypatch, 0, 137)

    assert _run(checkout, replace(RUNNER, junit=())) == (NOT_RUN, False)


@pytest.mark.spec063_AC8
@pytest.mark.parametrize("codes", [(1,), (0, 1)])
def test_docker_that_stopped_answering_is_named(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, codes: tuple[int, ...]
) -> None:
    """Neither an install nor a test is blamed for docker being gone."""
    _docker(monkeypatch, *codes, available=False)

    assert _run(checkout) == (NO_CONTAINERS, False)


@pytest.mark.spec063_AC8
def test_a_missing_docker_command_gives_no_verdict(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without docker installed the run says so instead of crashing."""
    monkeypatch.setenv("PATH", str(checkout))

    assert _run(checkout) == (NO_CONTAINERS, False)


@pytest.mark.spec063_AC3
@pytest.mark.spec063_AC4
def test_only_the_install_container_has_network(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Installing may download; the test may not."""
    boxes = _docker(monkeypatch, 0, 0)

    _run(checkout)

    assert [box.network for box in boxes] == [True, False]


@pytest.mark.spec063_AC3
def test_a_link_already_in_the_copy_is_not_written_through(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An install that leaves a link where the test goes changes nothing outside the copy."""
    outside = tmp_path / "outside"
    outside.write_text("kept", encoding="utf-8")

    def plant(box: docker.Box, seconds: int) -> docker.Ran:
        """Act as an install command that plants the link."""
        folder = box.folders[0][0]
        (folder / "tests").mkdir()
        (folder / "tests" / "test_a.py").symlink_to(outside)
        return docker.Ran(0)

    monkeypatch.setattr(docker, "run", plant)

    assert _run(checkout) == (NOT_A_TEST_FILE.format(path="tests/test_a.py"), False)
    assert outside.read_text(encoding="utf-8") == "kept"


@pytest.mark.spec063_AC8
def test_a_run_ended_by_a_signal_is_not_a_failing_test(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Also with no report to ask for."""
    _docker(monkeypatch, 0, 143)

    assert _run(checkout, replace(RUNNER, junit=())) == (NOT_RUN, False)


def _install_leaves(monkeypatch: pytest.MonkeyPatch, leave: Callable[[Path], None]) -> None:
    """Act as an install command that leaves something behind; every test then passes."""

    def run(box: docker.Box, seconds: int) -> docker.Ran:
        """Change the folder in the install container, and write a report in the test one."""
        if box.network:
            leave(box.folders[0][0])
        else:
            (box.folders[2][0] / "report.xml").write_text("<testsuite/>", encoding="utf-8")
        return docker.Ran(0)

    monkeypatch.setattr(docker, "run", run)


@pytest.mark.spec063_AC4
@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such file")
def test_a_pipe_left_by_the_install_is_left_out(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A special file cannot be copied and no test needs it."""
    _install_leaves(monkeypatch, lambda folder: os.mkfifo(folder / "pipe"))

    assert _run(checkout) == ("", True)


@pytest.mark.spec063_AC8
def test_installed_files_that_cannot_be_copied_are_said_to_be(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The step says so instead of blaming the install command or crashing."""
    _install_leaves(monkeypatch, lambda folder: None)

    def refuse(*args: object, **options: object) -> None:
        """Fail the way reading a file with no permission does."""
        raise PermissionError("denied")

    monkeypatch.setattr("shutil.copytree", refuse)

    assert _run(checkout) == (NOT_COPIED, False)
