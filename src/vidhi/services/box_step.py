"""Runs one team step with its commands in a container and brings the work back.

Claude Code and its file tools run outside, in a clone of the step's branch. Every command of the
team goes through a wrapper into the container.
"""

import subprocess
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

from vidhi.adapters import docker
from vidhi.adapters.box_files import read_bundle as read_bundle
from vidhi.adapters.box_install import InstallError
from vidhi.adapters.claude_cli import ClaudeOutput
from vidhi.adapters.door import Reach
from vidhi.adapters.git import commit_id, run_git
from vidhi.adapters.git_branch import current_branch
from vidhi.adapters.team_clone import (
    MERGE_NAME,
    default_instructions,
    default_settings,
    start_on,
    take_work,
    team_clone,
)
from vidhi.core.door_rules import refusal_words
from vidhi.core.project import Project, load_project
from vidhi.core.runners import Runner
from vidhi.services.box_claude import Asked, check_claude, run_claude
from vidhi.services.box_commands import HostCommands
from vidhi.services.box_guard import refused_paths
from vidhi.services.box_watch import Limits
from vidhi.services.box_work import bring, install, release, services
from vidhi.services.team_box import BoxError, BoxSetup, open_box

NO_DEFAULT_IMAGE = (
    "The team's commands run in the project's default image, and the project names none. Set "
    "[tests] image in the project settings."
)
NO_CONTAINER = (
    "The team's commands cannot be run in a container, so the step did not start. Run it where "
    "Docker works."
)
NOT_FETCHED = " The image {image} could not be fetched."
NO_DEFAULT_BRANCH = (
    "The default branch is not known, so the step did not start: set VIDHI_DEFAULT_BRANCH in "
    "the workflow."
)
NO_PLUGIN = (
    "The harness's plugin folder is not known, so the step did not start: set VIDHI_PLUGIN_DIR "
    "in the workflow."
)
CLASH = "Two kinds of test give {name} different values. Give it one value in all of them."
NO_BRANCH = "The team ended on no branch with new commits, so they could not be taken."
# How often the container is looked at while Claude runs, and how many tries of the way out in a
# row have to fail before it counts as gone. A short shortage of memory or processes passes by then.
WATCH_SECONDS = 10
FAILED_TRIES = 6
# Longer than any file tool can take.
FREEZE_SECONDS = 10 * 60
# How long the plugin check may take.
CHECK_SECONDS = 5 * 60


@dataclass(frozen=True)
class _Settled:
    """What a step takes from the default branch on the server when it starts."""

    commit: str
    folder: Path
    project: Project
    values: tuple[tuple[str, str], ...]
    plugin: Path


class BoxedStep:
    """Starts Claude for a step the way run_claude_process does, with its commands in the
    container."""

    def __init__(
        self, checkout: Path, *, plugin: Path | None, default: str, reach: Reach | None = None
    ) -> None:
        """Keep where things are; nothing starts yet, and what is missing is told at start."""
        self.checkout = checkout
        self.plugin = plugin
        self.default = default
        self.reach = reach
        # The websites, requests and files the last run was refused.
        self.refused: tuple[str, ...] = ()
        # Files outside that the harness waits for in the next run.
        self._returned: tuple[Path, ...] = ()
        self._continues = ""

    def continues(self, branch: str) -> None:
        """Start the next run on this branch, when the server has it and it is not the default."""
        self._continues = "" if branch == self.default else branch

    def returns(self, file: Path) -> None:
        """Let the next run write this file, which the harness waits for."""
        self._returned = (file,)

    def check(self, command: list[str], env: dict[str, str]) -> str:
        """Run a command of Claude that does no work, such as the plugin check. It starts only
        when the step's container could be made. Gives what it printed."""
        self.refused = ()
        with self._reasons([]), self._folder() as folder:
            settled = self._settled(folder, env)
            return check_claude(command, env, settled.plugin, folder, CHECK_SECONDS)

    def __call__(
        self, command: list[str], env: dict[str, str], *, timeout_s: float | None = None
    ) -> ClaudeOutput:
        """Prepare the clone, services and container, run Claude and take its commits back."""
        self.refused = ()
        returned, self._returned = self._returned, ()
        said: list[ClaudeOutput] = []
        with self._reasons(said):
            self._run(command, env, timeout_s, returned, said)
        return said[0]

    @contextmanager
    def _reasons(self, said: list[ClaudeOutput]) -> Generator[None]:
        """Turn every failure into a BoxError with the reason, what was refused and what Claude
        said by then."""
        try:
            yield
        except subprocess.CalledProcessError as error:
            why = f"A git command failed: {(error.stderr or str(error)).strip()}"
            raise self._failure(why, said) from None
        except (ValueError, InstallError, OSError) as error:
            raise self._failure(str(error), said) from None

    def _failure(self, why: str, said: list[ClaudeOutput]) -> BoxError:
        """The error to raise. What was refused is often the cause, so it is named too."""
        return BoxError(why + refusal_words(self.refused), said[0] if said else None)

    @contextmanager
    def _folder(self) -> Generator[Path]:
        """A temporary folder for one start of Claude."""
        # The team may leave folders that cannot be removed; that must not cost the step its work.
        with tempfile.TemporaryDirectory(prefix="vidhi-step-", ignore_cleanup_errors=True) as made:
            yield Path(made).resolve()

    def _settled(self, folder: Path, env: dict[str, str]) -> _Settled:
        """The default branch's settings, after checking that the step can have its container."""
        if not self.default:
            raise BoxError(NO_DEFAULT_BRANCH)
        if not self.plugin:
            raise BoxError(NO_PLUGIN)
        settled = folder / "default"
        commit = self._default_commit(env)
        default_settings(self.checkout, commit, settled)
        project = load_project(self.checkout, settings=settled)
        if not project.test_image:
            raise BoxError(NO_DEFAULT_IMAGE)
        values = fixed_values(project.runners)
        if not docker.available():
            raise BoxError(NO_CONTAINER)
        if not docker.fetch(project.test_image):
            raise BoxError(NO_CONTAINER + NOT_FETCHED.format(image=project.test_image))
        return _Settled(commit, settled, project, values, self.plugin)

    def _run(
        self,
        command: list[str],
        env: dict[str, str],
        timeout_s: float | None,
        returned: tuple[Path, ...],
        said: list[ClaudeOutput],
    ) -> None:
        """Make the container, run Claude beside it and take its commits back. What Claude
        printed is added to said."""
        # Git in the container needs a name to commit under, also when the run names nobody.
        author = {name.replace("COMMITTER", "AUTHOR"): text for name, text in MERGE_NAME.items()}
        env = {**MERGE_NAME, **author, **env}
        with self._folder() as folder:
            settled = self._settled(folder, env)
            project = settled.project
            branch = current_branch(self.checkout)
            work, temp, private = folder / "work", folder / "team", folder / "claude"
            for each in (temp, private / "home", private / "tmp", private / "claude-tmp"):
                each.mkdir(parents=True)
            team_clone(self.checkout, work)
            host = HostCommands(
                self.checkout,
                env["HARNESS_ROLE"],
                settled.commit,
                env,
                branch="" if branch == self.default else branch,
            )
            if not host.branch and start_on(self.checkout, work, self._continues):
                host.branch = self._continues
            setup = BoxSetup(
                image=project.test_image,
                work=work,
                temp=temp,
                claude_temp=private / "claude-tmp",
                plugin=settled.plugin,
                sites=project.allowed_sites,
                env=env,
                commands=host,
                settings=settled.folder,
                values=settled.values,
                returned=returned,
            )
            instructions = default_instructions(self.checkout, settled.commit)
            asked = Asked(command, env, timeout_s, private, instructions)
            with (
                services(project) as network,
                open_box(replace(setup, network=network), self.reach) as team,
            ):
                try:
                    release(team)
                    install(team, project.runners)
                    limits = Limits(WATCH_SECONDS, FAILED_TRIES, FREEZE_SECONDS)
                    run_claude(team, asked, limits, said)
                finally:
                    self.refused = team.refused() + refused_paths(team.box)
                if said[0].timed_out:
                    return
                release(team)
                new = "" if branch == self.default else branch
                name, head, bundle = bring(team, host.branch or new)
            self._take(host.branch or new or name, head, bundle)

    def _take(self, branch: str, head: str, bundle: bytes) -> None:
        """Move the checkout to the team's commit. With no new commit the checkout is not
        touched, so the files the harness laid over it stay."""
        if not bundle and head == commit_id(self.checkout, "HEAD"):
            return
        if not branch and current_branch(self.checkout):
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
