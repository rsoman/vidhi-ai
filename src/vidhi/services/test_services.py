"""Starts the services one test run talks to, says why one failed, and removes them all."""

import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field

from vidhi.adapters import docker
from vidhi.adapters.processes import endings_raise
from vidhi.core.service_settings import Service
from vidhi.core.test_runs import (
    NO_CONTAINERS,
    NO_SERVICE_DIGEST,
    SERVICE_NOT_FETCHED,
    SERVICE_NOT_READY,
    SERVICE_OUT_OF_MEMORY,
    SERVICE_STOPPED,
    FileRun,
    duration_words,
    stopped_file,
)

# How long a service may take to become ready.
READY_SECONDS = 120


@dataclass
class Started:
    """The services of one run: the network to join, or why there is none to join."""

    network: str = ""
    problem: FileRun | None = None
    services: list[tuple[Service, str]] = field(default_factory=list[tuple[Service, str]])

    def failed(self) -> FileRun | None:
        """The problem of the first service that no longer runs as it should, or None."""
        for service, name in self.services:
            problem = _stopped(service, docker.state(name))
            if problem:
                return problem
        return None


@contextmanager
def running(
    services: tuple[Service, ...], *, holder_image: str, user: str, seconds: int
) -> Generator[Started]:
    """Run the services for a block of code, and remove them and their data afterwards. seconds
    is what is left for the whole run."""
    made: list[str] = []
    started = Started()
    # A request to end the harness becomes an error here, so that the removal below still happens.
    with endings_raise():
        try:
            started.problem = _start(started, services, holder_image, user, made)
            if not started.problem:
                started.problem = _wait(started, seconds)
            yield started
        finally:
            for name in reversed(made):
                docker.remove(name)


def _start(
    started: Started, services: tuple[Service, ...], image: str, user: str, made: list[str]
) -> FileRun | None:
    """Start every service on a network of their own, noting each container made."""
    problem = image_problem(services)
    if problem:
        return FileRun(False, problem=problem)
    started.network = docker.hold(image, user)
    if not started.network:
        return FileRun(False, problem=NO_CONTAINERS)
    made.append(started.network)
    for service in services:
        name = docker.start(started.network, service.image, service.env)
        if not name:
            return FileRun(False, problem=SERVICE_STOPPED.format(name=service.name))
        made.append(name)
        started.services.append((service, name))
    return None


def image_problem(services: tuple[Service, ...]) -> str:
    """Why a service's image cannot be used, fetching each one, or nothing."""
    for service in services:
        if "@sha256:" not in service.image:
            return NO_SERVICE_DIGEST.format(image=service.image)
        if not docker.fetch(service.image):
            return SERVICE_NOT_FETCHED.format(name=service.name)
    return ""


def _wait(started: Started, seconds: int) -> FileRun | None:
    """Wait until every service says it is ready."""
    limit = min(READY_SECONDS, seconds)
    end = time.monotonic() + limit
    for service, name in started.services:
        while True:
            problem = _stopped(service, docker.state(name))
            if problem:
                return problem
            left = max(1, int(end - time.monotonic()))
            if docker.succeeds_in(name, service.ready, left):
                break
            if time.monotonic() >= end:
                return _not_ready(service, limit, seconds)
            time.sleep(0.5)
    return None


def _not_ready(service: Service, limit: int, seconds: int) -> FileRun:
    """What to say when the wait ran out: the service's fault, unless the run had less time."""
    if limit < READY_SECONDS:
        return stopped_file(seconds)
    said = SERVICE_NOT_READY.format(name=service.name, time=duration_words(limit))
    return FileRun(False, problem=said)


def _stopped(service: Service, state: docker.State) -> FileRun | None:
    """Why a service that should be running is a problem, or None."""
    if state.out_of_memory:
        return FileRun(False, problem=SERVICE_OUT_OF_MEMORY.format(name=service.name))
    if not state.running:
        return FileRun(False, problem=SERVICE_STOPPED.format(name=service.name))
    return None
