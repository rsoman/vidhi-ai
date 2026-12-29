"""Runs one team step wholly in the container and brings its work back."""

import os
import subprocess
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import IO

from vidhi.adapters import docker
from vidhi.adapters.box_files import hand_back, read_bundle
from vidhi.adapters.box_install import InstallError
from vidhi.adapters.claude_cli import ClaudeOutput
from vidhi.adapters.door import Reach
from vidhi.adapters.git import commit_id, run_git
from vidhi.adapters.git_branch import current_branch
from vidhi.adapters.team_clone import (
    MERGE_NAME,
    default_instructions,
    default_settings,
    take_work,
    team_clone,
)
from vidhi.core.claude_sign_in import API_KEY, SUBSCRIPTION, Kind
from vidhi.core.door_rules import refusal_words
from vidhi.core.project import Project, load_project
from vidhi.core.runners import Runner
from vidhi.core.service_settings import Service
from vidhi.core.test_runs import INSTALL_SECONDS
from vidhi.services import test_services
from vidhi.services.box_commands import HostCommands
from vidhi.services.team_box import BoxError, BoxSetup, TeamBox, open_box

NO_DEFAULT_IMAGE = (
    "The team's commands run in the project's default image, and the project names none. Set "
    "[tests] image in the project settings."
)
CLASH = "Two kinds of test give {name} different values. Give it one value in all of them."
GONE = "The container could no longer be used, so the step stopped."
NOT_INSTALLED = "The install command failed, so the step did not start. It printed:\n{said}"
NOT_TAKEN_OUT = "The team's commits could not be taken out of the container."
NO_BRANCH = "The team ended on no branch with new commits, so they could not be taken."
# How much of a failed install's output is shown.
SAID = 2000
# How long the services may take.
SERVICE_SECONDS = 5 * 60
# Writing the file of commits inside the container.
BUNDLE_SECONDS = 5 * 60
# How long the plugin check may take.
CHECK_SECONDS = 5 * 60
NO_DEFAULT_BRANCH = (
    "The default branch is not known, so the step did not start: set VIDHI_DEFAULT_BRANCH in "
    "the workflow."
)
NO_PLUGIN = "The harness's plugin folder is not known, so the step did not start."
NO_CLAUDE = "Claude Code is not installed, so the step did not start."


class BoxedStep:
    """Starts Claude for a step the way run_claude_process does, but all of it in the container."""

    def __init__(
        self,
        checkout: Path,
        *,
        plugin: Path | None,
        claude: Path | None,
        default: str,
        reach: Reach | None = None,
    ) -> None:
        """Keep where things are; nothing starts yet, and what is missing is told at start."""
        self.checkout = checkout
        self.plugin = plugin
        self.claude = claude
        self.default = default
        self.reach = reach
        # The websites and requests the last run was refused.
        self.refused: tuple[str, ...] = ()
        # A file outside that the team is to write, if the harness waits for one.
        self._returned: Path | None = None

    def returns(self, file: Path) -> None:
        """Have the next run bring back the file the team writes at this path."""
        self._returned = file

    def __call__(
        self, command: list[str], env: dict[str, str], *, timeout_s: float | None = None
    ) -> ClaudeOutput:
        """Prepare the clone, services and container, run Claude and take its commits back."""
        return self._run(command, env, timeout_s=timeout_s, work_wanted=True)

    def check(self, command: list[str], env: dict[str, str]) -> str:
        """Run a command of Claude that does no work, such as the plugin check: no installs or
        services, and nothing is taken back. Gives what it printed."""
        return self._run(command, env, timeout_s=CHECK_SECONDS, work_wanted=False).stdout

    def _run(
        self,
        command: list[str],
        env: dict[str, str],
        *,
        timeout_s: float | None,
        work_wanted: bool,
    ) -> ClaudeOutput:
        """One run in the container. Every failure comes out as BoxError with the reason."""
        self.refused = ()
        said: list[ClaudeOutput] = []
        try:
            self._boxed(command, env, said, timeout_s=timeout_s, work_wanted=work_wanted)
        except subprocess.CalledProcessError as error:
            why = f"A git command failed: {(error.stderr or str(error)).strip()}"
            raise self._failure(why, said) from None
        except (ValueError, InstallError, OSError) as error:
            raise self._failure(str(error), said) from None
        return said[0]

    def _failure(self, message: str, said: list[ClaudeOutput]) -> BoxError:
        """The error to raise, naming what the container was refused: often that is the cause."""
        return BoxError(message + refusal_words(self.refused), said[0] if said else None)

    def _boxed(
        self,
        command: list[str],
        env: dict[str, str],
        said: list[ClaudeOutput],
        *,
        timeout_s: float | None,
        work_wanted: bool,
    ) -> None:
        """Make the container, run the command in it and add what it printed to said."""
        plugin, claude = self._installed()
        # Git in the container needs a name to commit under, also when the run names nobody.
        author = {name.replace("COMMITTER", "AUTHOR"): text for name, text in MERGE_NAME.items()}
        env = {**MERGE_NAME, **author, **env}
        # The team may leave folders that cannot be removed; that must not cost the step its work.
        with tempfile.TemporaryDirectory(
            prefix="vidhi-step-", ignore_cleanup_errors=True
        ) as folder:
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
            returned = self._returned if work_wanted else None
            out = Path(folder) / "out"
            out.mkdir()
            setup = BoxSetup(
                image=project.test_image,
                work=work,
                plugin=plugin,
                claude=claude,
                sites=project.allowed_sites,
                kind=kind,
                secret=secret,
                commands=host,
                instructions=default_instructions(self.checkout, settings_commit),
                settings=settled,
                values=values,
                returned=(out, returned.parent) if returned else None,
            )
            with (
                _services(project if work_wanted else None) as network,
                open_box(replace(setup, network=network), self.reach) as team,
            ):
                try:
                    if work_wanted:
                        _install(team, project.runners, env)
                    said.append(team(command, env, timeout_s=timeout_s))
                finally:
                    self.refused = team.refused()
                if team.broken.is_set():
                    raise BoxError(GONE)
                if said[0].timed_out or not work_wanted:
                    return
                new = "" if branch == self.default else branch
                name, head, bundle = _bring(team, host.branch or new, env)
            # The container is gone by now, so nothing changes what is read and taken.
            if returned:
                hand_back(out / returned.name, returned)
                self._returned = None
            self._take(host.branch or new or name, head, bundle)

    def _installed(self) -> tuple[Path, Path]:
        """The plugin folder and Claude Code, or a BoxError naming what is missing."""
        if not self.default:
            raise BoxError(NO_DEFAULT_BRANCH)
        if not self.plugin:
            raise BoxError(NO_PLUGIN)
        if not self.claude:
            raise BoxError(NO_CLAUDE)
        return self.plugin, self.claude

    def _take(self, branch: str, head: str, bundle: bytes) -> None:
        """Move the checkout to the team's commit. With no new commit on the same branch nothing
        is touched, so what the harness laid over the checkout stays."""
        current = current_branch(self.checkout)
        same = not bundle and head == commit_id(self.checkout, "HEAD")
        if same and branch in ("", current):
            return
        if not branch and current:
            raise ValueError(NO_BRANCH)
        take_work(self.checkout, branch, head, bundle, default=self.default)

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


def _sign_in(env: dict[str, str]) -> tuple[Kind, str]:
    """Which Claude sign-in the run has, and its secret."""
    key = env.get("ANTHROPIC_API_KEY")
    if key:
        return API_KEY, key
    return SUBSCRIPTION, env.get("CLAUDE_CODE_OAUTH_TOKEN", "")


@contextmanager
def _services(project: Project | None) -> Generator[str]:
    """Run the services of every kind of test and give the network to join, or nothing when
    there are none. A service that stops during the block raises BoxError."""
    found: dict[str, Service] = {}
    for runner in project.runners if project else ():
        for service in runner.services:
            found.setdefault(service.name, service)
    if not project or not found:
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
        if not runner.install:
            continue
        with tempfile.TemporaryFile() as log:
            words = list(runner.install)
            if not team.run(words, env, folder=runner.cwd, seconds=INSTALL_SECONDS, log=log):
                raise BoxError(NOT_INSTALLED.format(said=_end_of(log)))


def _end_of(log: IO[bytes]) -> str:
    """The last of what a command inside printed."""
    log.seek(max(0, log.seek(0, os.SEEK_END) - SAID))
    return log.read().decode(errors="replace").strip()


def _bring(team: TeamBox, branch: str, env: dict[str, str]) -> tuple[str, str, bytes]:
    """Have the container write down its commits, end it, and read them."""
    if not docker.state(team.name).running or not team.answers():
        raise BoxError(GONE)
    out = team.folder / "sign" / "commits"
    python = str(team.folder / "harness" / "bin" / "python")
    command = [python, "-I", "-m", "vidhi.adapters.box_bundle", str(out), branch]
    with tempfile.TemporaryFile() as log:
        if not team.run(command, env, seconds=BUNDLE_SECONDS, log=log):
            raise BoxError(f"{NOT_TAKEN_OUT} {_end_of(log)}")
    # Nothing of the team runs any more while the file is read.
    docker.remove(team.name)
    return read_bundle(out)
