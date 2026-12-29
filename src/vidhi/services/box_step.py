"""Runs one team step wholly in the container and brings its work back."""

import base64
import binascii
import json
import os
import stat
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

from vidhi.adapters import docker
from vidhi.adapters.claude_cli import ClaudeOutput
from vidhi.adapters.door import Reach
from vidhi.adapters.git import commit_id, run_git
from vidhi.adapters.git_branch import current_branch
from vidhi.adapters.team_clone import (
    default_instructions,
    default_settings,
    take_work,
    team_clone,
)
from vidhi.core.claude_sign_in import API_KEY, SUBSCRIPTION, Kind
from vidhi.core.project import Project, load_project
from vidhi.core.runners import Runner
from vidhi.core.service_settings import Service
from vidhi.core.test_runs import INSTALL_FAILED, INSTALL_SECONDS
from vidhi.services import test_services
from vidhi.services.box_commands import HostCommands
from vidhi.services.team_box import BoxError, BoxSetup, TeamBox, open_box

NO_DEFAULT_IMAGE = (
    "The team's commands run in the project's default image, and the project names none. Set "
    "[tests] image in the project settings."
)
CLASH = "Two kinds of test give {name} different values. Give it one value in all of them."
GONE = "The container could no longer be used, so the step stopped."
# How long the services may take, and the largest file of commits read from the container.
SERVICE_SECONDS = 5 * 60
BUNDLE_LIMIT = 200 * 1024 * 1024
# Writing the file of commits inside the container.
BUNDLE_SECONDS = 5 * 60


class BoxedStep:
    """Starts Claude for a step the way run_claude_process does, but all of it in the container."""

    def __init__(
        self,
        checkout: Path,
        *,
        plugin: Path,
        claude: Path,
        default: str,
        reach: Reach | None = None,
    ) -> None:
        """Keep where things are; nothing starts yet."""
        self.checkout = checkout
        self.plugin = plugin
        self.claude = claude
        self.default = default
        self.reach = reach
        # The websites and requests the last run was refused.
        self.refused: tuple[str, ...] = ()

    def __call__(
        self, command: list[str], env: dict[str, str], *, timeout_s: float | None = None
    ) -> ClaudeOutput:
        """Prepare the clone, services and container, run Claude and take its commits back."""
        self.refused = ()
        with tempfile.TemporaryDirectory(prefix="vidhi-step-") as folder:
            settled = Path(folder) / "default"
            settings_commit = self._default_commit(env)
            default_settings(self.checkout, settings_commit, settled)
            project = load_project(self.checkout, settings=settled)
            if not project.test_image:
                raise BoxError(NO_DEFAULT_IMAGE)
            values = fixed_values(project.runners)
            branch = current_branch(self.checkout)
            work = Path(folder) / "work"
            team_clone(self.checkout, work)
            kind, secret = _sign_in(env)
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
                plugin=self.plugin,
                claude=self.claude,
                sites=project.allowed_sites,
                kind=kind,
                secret=secret,
                commands=host,
                instructions=default_instructions(self.checkout, settings_commit),
                settings=settled,
                values=values,
            )
            with (
                _services(project) as network,
                open_box(replace(setup, network=network), self.reach) as team,
            ):
                _install(team, project.runners, env)
                try:
                    output = team(command, env, timeout_s=timeout_s)
                finally:
                    self.refused = team.refused()
                if output.timed_out:
                    return output
                head, bundle = _bring(team, host.branch or branch, env)
            take_work(self.checkout, host.branch or branch, head, bundle, default=self.default)
        return output

    def _default_commit(self, env: dict[str, str]) -> str:
        """The default branch's commit on the server now."""
        run_git(self.checkout, "fetch", "-q", "origin", self.default, added_env=dict(env))
        return commit_id(self.checkout, f"refs/remotes/origin/{self.default}")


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


def read_bundle(path: Path, *, limit: int = BUNDLE_LIMIT) -> tuple[str, bytes]:
    """The commit and commits the container wrote down. Only an ordinary file of a sensible size
    is read; anything else raises ValueError."""
    try:
        found = path.lstat()
        if not stat.S_ISREG(found.st_mode) or found.st_size > limit:
            raise ValueError("The container's commits are not in a file that may be read.")
        opened = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(opened, "rb") as file:
            data: Any = json.loads(file.read(limit + 1))
        head, bundle = cast(dict[str, Any], data)["head"], data["bundle"]
        if not isinstance(head, str) or not isinstance(bundle, str):
            raise ValueError("The container's commits are not of the expected shape.")
        return head, base64.b64decode(bundle, validate=True)
    except (OSError, KeyError, TypeError, binascii.Error) as error:
        raise ValueError(f"The container's commits could not be read: {error}") from None


def _sign_in(env: dict[str, str]) -> tuple[Kind, str]:
    """Which Claude sign-in the run has, and its secret."""
    key = env.get("ANTHROPIC_API_KEY")
    if key:
        return API_KEY, key
    return SUBSCRIPTION, env.get("CLAUDE_CODE_OAUTH_TOKEN", "")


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


def _install(team: TeamBox, runners: tuple[Runner, ...], env: dict[str, str]) -> None:
    """Install what each kind of test needs, inside the container."""
    for runner in runners:
        if runner.install and not team.run(
            list(runner.install), env, folder=runner.cwd, seconds=INSTALL_SECONDS
        ):
            raise BoxError(INSTALL_FAILED)


def _bring(team: TeamBox, branch: str, env: dict[str, str]) -> tuple[str, bytes]:
    """Have the container write down its commits, and read them."""
    if not docker.state(team.name).running or not team.answers():
        raise BoxError(GONE)
    out = team.folder / "sign" / "commits"
    python = str(team.folder / "harness" / "bin" / "python")
    command = [python, "-m", "vidhi.adapters.box_bundle", str(out), branch]
    if not team.run(command, env, seconds=BUNDLE_SECONDS):
        raise BoxError("The team's commits could not be taken out of the container.")
    return read_bundle(out)
