"""Runs one team step with its commands in a container and brings the work back.

Claude Code and its file tools run outside, in a clone of the step's branch. Every command of the
team goes through a wrapper into the container.
"""

import os
import stat
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import IO

from vidhi.adapters import docker
from vidhi.adapters.claude_cli import ClaudeOutput
from vidhi.adapters.door import Reach
from vidhi.adapters.freeze import Freeze
from vidhi.adapters.git import commit_id, run_git
from vidhi.adapters.git_branch import current_branch
from vidhi.adapters.team_clone import (
    MERGE_NAME,
    default_instructions,
    default_settings,
    take_work,
    team_clone,
)
from vidhi.core.project import Project, load_project
from vidhi.core.runners import Runner
from vidhi.core.service_settings import Service
from vidhi.core.test_runs import INSTALL_SECONDS
from vidhi.services import test_services
from vidhi.services.box_claude import Asked, run_claude
from vidhi.services.box_commands import HostCommands
from vidhi.services.box_guard import GONE, refused_paths
from vidhi.services.box_watch import Limits
from vidhi.services.team_box import BoxError, BoxSetup, TeamBox, open_box

NO_DEFAULT_IMAGE = (
    "The team's commands run in the project's default image, and the project names none. Set "
    "[tests] image in the project settings."
)
CLASH = "Two kinds of test give {name} different values. Give it one value in all of them."
NOT_INSTALLED = "The install command failed, so the step did not start. It printed:\n{said}"
NOT_TAKEN_OUT = "The team's commits could not be taken out of the container."
NO_BRANCH = "The team ended on no branch with new commits, so they could not be taken."
# How much of a failed install's output is shown.
SAID = 2000
# How long the services may take, and the largest file of commits read from the container.
SERVICE_SECONDS = 5 * 60
BUNDLE_LIMIT = 200 * 1024 * 1024
# Writing the file of commits inside the container.
BUNDLE_SECONDS = 5 * 60
# How often the container is looked at while Claude runs, and how many tries of the way out in a
# row have to fail before it counts as gone. A short shortage of memory or processes passes by then.
WATCH_SECONDS = 10
FAILED_TRIES = 6
# Longer than any file tool can take.
FREEZE_SECONDS = 10 * 60


class BoxedStep:
    """Starts Claude for a step the way run_claude_process does, with its commands in the
    container."""

    def __init__(
        self, checkout: Path, *, plugin: Path, default: str, reach: Reach | None = None
    ) -> None:
        """Keep where things are; nothing starts yet."""
        self.checkout = checkout
        self.plugin = plugin
        self.default = default
        self.reach = reach
        # The websites, requests and files the last run was refused.
        self.refused: tuple[str, ...] = ()

    def __call__(
        self, command: list[str], env: dict[str, str], *, timeout_s: float | None = None
    ) -> ClaudeOutput:
        """Prepare the clone, services and container, run Claude and take its commits back."""
        self.refused = ()
        # Git in the container needs a name to commit under, also when the run names nobody.
        author = {name.replace("COMMITTER", "AUTHOR"): text for name, text in MERGE_NAME.items()}
        env = {**MERGE_NAME, **author, **env}
        # The team may leave folders that cannot be removed; that must not cost the step its work.
        with tempfile.TemporaryDirectory(prefix="vidhi-step-", ignore_cleanup_errors=True) as made:
            folder = Path(made).resolve()
            settled = folder / "default"
            settings_commit = self._default_commit(env)
            default_settings(self.checkout, settings_commit, settled)
            project = load_project(self.checkout, settings=settled)
            if not project.test_image:
                raise BoxError(NO_DEFAULT_IMAGE)
            values = fixed_values(project.runners)
            branch = current_branch(self.checkout)
            work, temp, private = folder / "work", folder / "team", folder / "claude"
            for each in (temp, private / "home", private / "tmp", private / "claude-tmp"):
                each.mkdir(parents=True)
            team_clone(self.checkout, work)
            host = HostCommands(
                self.checkout,
                env["HARNESS_ROLE"],
                settings_commit,
                env,
                branch="" if branch == self.default else branch,
            )
            setup = BoxSetup(
                image=project.test_image,
                work=work,
                temp=temp,
                claude_temp=private / "claude-tmp",
                plugin=self.plugin,
                sites=project.allowed_sites,
                env=env,
                commands=host,
                settings=settled,
                values=values,
            )
            instructions = default_instructions(self.checkout, settings_commit)
            asked = Asked(command, env, timeout_s, private, instructions)
            said: list[ClaudeOutput] = []
            try:
                with (
                    _services(project) as network,
                    open_box(replace(setup, network=network), self.reach) as team,
                ):
                    try:
                        _release(team)
                        _install(team, project.runners)
                        limits = Limits(WATCH_SECONDS, FAILED_TRIES, FREEZE_SECONDS)
                        run_claude(team, asked, limits, said)
                    finally:
                        self.refused = team.refused() + refused_paths(team.box)
                    if said[0].timed_out:
                        return said[0]
                    _release(team)
                    new = "" if branch == self.default else branch
                    name, head, bundle = _bring(team, host.branch or new)
                self._take(host.branch or new or name, head, bundle)
            except ValueError as error:
                raise BoxError(str(error), said[0] if said else None) from None
        return said[0]

    def _take(self, branch: str, head: str, bundle: bytes) -> None:
        """Move the checkout to the team's commit."""
        if not branch and current_branch(self.checkout):
            if bundle or head != commit_id(self.checkout, "HEAD"):
                raise ValueError(NO_BRANCH)
            return
        take_work(self.checkout, branch, head, bundle, default=self.default)

    def _default_commit(self, env: dict[str, str]) -> str:
        """The default branch's commit on the server now."""
        run_git(self.checkout, "fetch", "-q", "origin", self.default, added_env=dict(env))
        return commit_id(self.checkout, f"refs/remotes/origin/{self.default}")


def _release(team: TeamBox) -> None:
    """Let the container run before the harness needs it, whatever a file tool left behind."""
    if not Freeze(team.box, team.name).release_all():
        raise BoxError(GONE)


def fixed_values(runners: tuple[Runner, ...]) -> tuple[tuple[str, str], ...]:
    """The fixed values of every kind of test together. Raises BoxError when two disagree."""
    values: dict[str, str] = {}
    for runner in runners:
        for name, value in runner.env.items():
            if "{junit}" in value:
                continue
            if values.setdefault(name, value) != value:
                raise BoxError(CLASH.format(name=name))
    return tuple(values.items())


def read_bundle(path: Path, *, limit: int = BUNDLE_LIMIT) -> tuple[str, str, bytes]:
    """The branch, commit and commits the container wrote down. Only an ordinary file of a
    sensible size is read; anything else raises ValueError."""
    # Neither a link is followed nor a pipe waited for.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        with os.fdopen(os.open(path, flags), "rb") as file:
            found = os.fstat(file.fileno())
            if not stat.S_ISREG(found.st_mode) or found.st_size > limit:
                raise ValueError(
                    "The team's commits are too large, or not in a file that may be read."
                )
            first, bundle = file.readline(1000), file.read(limit)
    except OSError as error:
        raise ValueError(f"The container's commits could not be read: {error}") from None
    words = first.decode("utf-8", errors="replace").removesuffix("\n").split(" ")
    if len(words) != 2 or not first.endswith(b"\n"):
        raise ValueError("The container's commits are not of the expected shape.")
    return words[0], words[1], bundle


@contextmanager
def _services(project: Project) -> Generator[str]:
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


def _install(team: TeamBox, runners: tuple[Runner, ...]) -> None:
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


def _bring(team: TeamBox, branch: str) -> tuple[str, str, bytes]:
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
