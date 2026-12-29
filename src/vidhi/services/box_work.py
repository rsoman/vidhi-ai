"""The harness's own work around a step's container: services, installs and taking commits out."""

import os
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from typing import IO

from vidhi.adapters import docker
from vidhi.adapters.box_files import read_bundle
from vidhi.adapters.freeze import Freeze
from vidhi.core.project import Project
from vidhi.core.runners import Runner
from vidhi.core.service_settings import Service
from vidhi.core.test_runs import INSTALL_SECONDS
from vidhi.services import test_services
from vidhi.services.box_guard import GONE
from vidhi.services.team_box import BoxError, TeamBox

NOT_INSTALLED = "The install command failed, so the step did not start. It printed:\n{said}"
NOT_TAKEN_OUT = "The team's commits could not be taken out of the container."
# How much of a failed install's output is shown.
SAID = 2000
# How long the services may take.
SERVICE_SECONDS = 5 * 60
# Writing the file of commits inside the container.
BUNDLE_SECONDS = 5 * 60


def release(team: TeamBox) -> None:
    """Let the container run before the harness needs it, whatever a file tool left behind."""
    if not Freeze(team.box, team.name).release_all():
        raise BoxError(GONE)


@contextmanager
def services(project: Project) -> Generator[str]:
    """Run the services of every kind of test and give the network to join, or nothing when
    there are none. A service that stops during the block raises BoxError."""
    found: dict[str, Service] = {}
    for runner in project.runners:
        for service in runner.services:
            found.setdefault(service.name, service)
    if not found:
        yield ""
        return
    user = f"{os.getuid()}:{os.getgid()}"
    with test_services.running(
        tuple(found.values()),
        holder_image=project.test_image,
        user=user,
        seconds=SERVICE_SECONDS,
    ) as started:
        if started.problem:
            raise BoxError(started.problem.problem)
        yield started.network
        stopped = started.failed()
        if stopped:
            raise BoxError(stopped.problem)


def install(team: TeamBox, runners: tuple[Runner, ...]) -> None:
    """Install what each kind of test needs, inside the container."""
    for runner in runners:
        if not runner.install:
            continue
        with tempfile.TemporaryFile() as log:
            words = list(runner.install)
            if not team.run(words, folder=runner.cwd, seconds=INSTALL_SECONDS, log=log):
                raise BoxError(NOT_INSTALLED.format(said=_end_of(log)))


def _end_of(log: IO[bytes]) -> str:
    """The last of what a command inside printed."""
    log.seek(max(0, log.seek(0, os.SEEK_END) - SAID))
    return log.read().decode(errors="replace").strip()


def bring(team: TeamBox, branch: str) -> tuple[str, str, bytes]:
    """Have the container write down its commits, end it, and read them."""
    if not docker.state(team.name).running or not team.answers():
        raise BoxError(GONE)
    out = team.folder / "out" / "commits"
    python = str(team.folder / "harness" / "bin" / "python")
    command = [python, "-I", "-m", "vidhi.adapters.box_bundle", str(out), branch]
    with tempfile.TemporaryFile() as log:
        if not team.run(command, seconds=BUNDLE_SECONDS, log=log):
            raise BoxError(f"{NOT_TAKEN_OUT} {_end_of(log)}")
    # Nothing of the team runs any more while the file is read.
    docker.remove(team.name)
    return read_bundle(out)
