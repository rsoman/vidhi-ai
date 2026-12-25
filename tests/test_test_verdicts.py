"""A run in a container that did not really run the test is never counted as a failing test."""

from collections.abc import Generator
from contextlib import contextmanager, nullcontext
from dataclasses import replace
from pathlib import Path

import pytest

from vidhi.adapters import docker
from vidhi.core.project import Runner
from vidhi.core.test_runs import NO_CONTAINERS, NOT_A_TEST_FILE, NOT_RUN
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
    monkeypatch.setattr(docker, "overlay", lambda *folders: nullcontext("volume"))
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
@pytest.mark.parametrize("code", [137, 143])
def test_a_failure_with_no_report_is_not_a_failing_test(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """A test tool that writes reports and wrote none did not judge the test."""
    _docker(monkeypatch, 0, code)

    assert _run(checkout) == (NOT_RUN, False)


@pytest.mark.spec064_AC8
def test_a_failure_with_no_report_is_left_to_the_report_rule(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No report comes back, so the checks fail it and name the report setting."""
    _docker(monkeypatch, 0, 1)

    assert _run(checkout) == ("", False)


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
def test_a_link_left_where_the_test_goes_is_not_written_through(
    checkout: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """An install that leaves a link where the test goes changes nothing outside the folder."""
    outside = tmp_path / "outside"
    outside.write_text("kept", encoding="utf-8")
    (checkout / "tests" / "test_a.py").write_text("the test", encoding="utf-8")
    placed: list[str] = []

    def run(box: docker.Box, seconds: int) -> docker.Ran:
        """Plant the link while installing, and pass the test."""
        if box.network:
            folder = Path(box.folders[0][0])
            (folder / "tests").mkdir()
            (folder / "tests" / "test_a.py").symlink_to(outside)
        else:
            (Path(box.folders[2][0]) / "report.xml").write_text("<testsuite/>", encoding="utf-8")
        return docker.Ran(0)

    @contextmanager
    def overlay(lower: Path, upper: Path, work: Path) -> Generator[str]:
        """Note what is laid over the installed folder."""
        placed.append((upper / "tests" / "test_a.py").read_text(encoding="utf-8"))
        yield "volume"

    monkeypatch.setattr(docker, "run", run)
    monkeypatch.setattr(docker, "overlay", overlay)

    assert _run(checkout) == (NOT_A_TEST_FILE.format(path="tests/test_a.py"), False)
    assert placed == []
    assert outside.read_text(encoding="utf-8") == "kept"


@pytest.mark.spec063_AC8
def test_a_run_ended_by_a_signal_is_not_a_failing_test(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Also with no report to ask for."""
    _docker(monkeypatch, 0, 143)

    assert _run(checkout, replace(RUNNER, junit=())) == (NOT_RUN, False)


@pytest.mark.spec063_AC8
def test_a_volume_that_cannot_be_made_gives_no_verdict(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without the layered folder no test is run, so none is called failing."""
    boxes = _docker(monkeypatch, 0)
    monkeypatch.setattr(docker, "overlay", lambda *folders: nullcontext(""))

    assert _run(checkout) == (NO_CONTAINERS, False)
    assert len(boxes) == 1


@pytest.mark.spec063_AC3
def test_what_the_kernel_leaves_behind_is_wiped_by_a_container(
    checkout: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only the administrator can remove it, so it is removed from inside a container."""
    _docker(monkeypatch, 0, 0)
    wiped: list[tuple[Path, str]] = []
    monkeypatch.setattr(docker, "wipe", lambda folder, image: wiped.append((folder, image)))

    _run(checkout)

    assert [image for _, image in wiped] == ["python:3.12"]
    assert not wiped[0][0].exists()
