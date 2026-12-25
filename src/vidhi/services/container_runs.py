"""Runs a project's test files in containers: a copy of the code for each kind of test, installed
once, then one container without network for each file."""

import os
import shutil
import stat
import tempfile
import time
from contextlib import suppress
from dataclasses import dataclass, replace
from pathlib import Path

from vidhi.adapters import docker
from vidhi.adapters.git import export_commit
from vidhi.adapters.local_runs import read_report
from vidhi.adapters.processes import TimedOut
from vidhi.core.project import Runner
from vidhi.core.test_runs import (
    DOCKER_FAILED,
    INSTALL_FAILED,
    NO_CONTAINERS,
    NO_SERVICE_DIGEST,
    NO_VERDICT_FROM,
    NOT_A_TEST_FILE,
    NOT_RUN,
    OUT_OF_MEMORY,
    FileRun,
    stopped_file,
)
from vidhi.services import test_services

WORK, HOME, REPORT = "/work", "/home/run", "/report"
# The account "nobody", used when the harness itself runs as the administrator.
NOBODY = 65534
# Turns the copy into a new repository with one commit, then runs what comes after it.
PREPARE = (
    "git init -q && git add -A -f && git -c user.name=vidhi -c user.email=vidhi@localhost "
    'commit -q --no-verify --allow-empty -m copy && if [ "$#" -gt 0 ]; then exec "$@"; fi'
)


@dataclass(frozen=True)
class Copy:
    """One prepared copy of the code, or why it could not be prepared."""

    folder: Path
    problem: FileRun | None = None


class ContainerRuns:
    """The containers of one check. Its folders are removed when the check is closed."""

    def __init__(self, default_image: str):
        """Start with no copy prepared."""
        self._default_image = default_image
        self._root = Path(tempfile.mkdtemp(prefix="vidhi-check-"))
        self._copies: dict[tuple[Path, Runner], Copy] = {}
        # The image of the last test run, used to wipe what only a container can.
        self._wipe_with = ""

    def close(self) -> None:
        """Remove every copy, home and report folder."""
        if self._wipe_with:
            docker.wipe(self._root, self._wipe_with)
        _remove(self._root)

    def prepare(self, checkout: Path, runner: Runner, *, seconds: int) -> FileRun | None:
        """Copy the checked-out commit and install what its tests need, once for each kind of test.
        Returns why that failed, or None."""
        unpinned = [s.image for s in runner.services if "@sha256:" not in s.image]
        if unpinned:
            return FileRun(False, problem=NO_SERVICE_DIGEST.format(image=unpinned[0]))
        key = (checkout, runner)
        if key not in self._copies:
            self._copies[key] = self._install(checkout, runner, seconds)
        return self._copies[key].problem

    def run_file(self, checkout: Path, runner: Runner, path: str, *, seconds: int) -> FileRun:
        """Run one test file of a prepared checkout in its own container."""
        copy = self._copies[(checkout, runner)]
        # The installed folder is only ever read. What a test writes goes to a layer of its own,
        # which is thrown away, so the next file sees the code as installed.
        upper, work = self._folder("upper"), self._folder("work")
        try:
            if not _place(checkout, copy.folder, upper, path):
                return FileRun(False, problem=NOT_A_TEST_FILE.format(path=path))
            self._wipe_with = runner.image or self._default_image
            with docker.overlay(copy.folder, upper, work) as volume:
                if not volume:
                    return FileRun(False, problem=NO_CONTAINERS)
                return self._test(volume, runner, path, seconds)
        finally:
            _remove(upper)

    def _install(self, checkout: Path, runner: Runner, seconds: int) -> Copy:
        """Make the copy and run the install command in it, with no keys."""
        folder, home = self._folder("code"), self._folder("home")
        export_commit(checkout, folder, self._root / f"{folder.name}.index")
        _give_away(folder)
        command = ("sh", "-c", PREPARE, "sh", *runner.install)
        box = self._box(runner, command, ((folder, WORK), (home, HOME)), network=True)
        try:
            ran = docker.run(box, seconds)
        except TimedOut:
            return Copy(folder, stopped_file(seconds))
        if ran.out_of_memory:
            return Copy(folder, FileRun(False, problem=OUT_OF_MEMORY))
        if _docker_failed(ran.code):
            return Copy(folder, FileRun(False, problem=NO_CONTAINERS))
        return Copy(folder, FileRun(False, problem=INSTALL_FAILED) if ran.code else None)

    def _test(self, volume: str, runner: Runner, path: str, seconds: int) -> FileRun:
        """Run one file without network and read its report."""
        home, report = self._folder("home"), self._folder("report")
        relative = Path(path).relative_to(runner.cwd).as_posix()
        place = f"{REPORT}/report.xml"
        command = tuple(
            part.replace("{path}", relative).replace("{junit}", place)
            for part in (*runner.command, *runner.junit)
        )
        env = tuple((name, text.replace("{junit}", place)) for name, text in runner.env.items())
        folders = ((volume, WORK), (home, HOME), (report, REPORT))
        box = replace(self._box(runner, command, folders), env=env)
        ran = _run_with_services(runner, box, seconds)
        if isinstance(ran, FileRun):
            return ran
        if ran.out_of_memory:
            return FileRun(False, problem=OUT_OF_MEMORY)
        # From here to the end: a run that never judged the test must not count as a failing test.
        if _docker_failed(ran.code):
            return FileRun(False, problem=NO_CONTAINERS)
        if ran.code >= NO_VERDICT_FROM:
            return FileRun(False, problem=NOT_RUN)
        result = read_report(ran.code == 0, report / "report.xml")
        return result

    def _box(
        self,
        runner: Runner,
        command: tuple[str, ...],
        folders: tuple[tuple[Path | str, str], ...],
        *,
        network: bool = False,
    ) -> docker.Box:
        """The container for one command of a runner."""
        workdir = (Path(WORK) / runner.cwd).as_posix()
        image = runner.image or self._default_image
        return docker.Box(image, command, folders, workdir, HOME, _user(), network)

    def _folder(self, kind: str) -> Path:
        """A new empty folder of this check that the container may write to."""
        folder = Path(tempfile.mkdtemp(prefix=f"{kind}-", dir=self._root))
        _give_away(folder)
        return folder


def _run_with_services(runner: Runner, box: docker.Box, seconds: int) -> docker.Ran | FileRun:
    """Run a test's container beside its services. Returns how it ended, or why the run cannot
    judge the test."""
    try:
        if not runner.services:
            return docker.run(box, seconds)
        end = time.monotonic() + seconds
        with test_services.running(
            runner.services, holder_image=box.image, user=box.user, seconds=seconds
        ) as services:
            if services.problem:
                return services.problem
            left = max(1, int(end - time.monotonic()))
            try:
                ran = docker.run(replace(box, shares=services.network), left)
            except TimedOut:
                # A test can hang because its service is gone, which is then what to say.
                return services.failed() or stopped_file(seconds)
            return services.failed() or ran
    except TimedOut:
        return stopped_file(seconds)


def _docker_failed(code: int) -> bool:
    """Whether a container ended badly because of docker itself, not what ran in it."""
    return code == DOCKER_FAILED or (code != 0 and not docker.available())


def _user() -> str:
    """The user the containers run as: the harness's own, but never the administrator."""
    user = getattr(os, "getuid", lambda: NOBODY)()
    group = getattr(os, "getgid", lambda: NOBODY)()
    return f"{user or NOBODY}:{group or NOBODY}"


def _give_away(folder: Path) -> None:
    """Hand a folder and what is in it to the container's user, when the harness is the
    administrator and so is not that user."""
    if getattr(os, "getuid", lambda: NOBODY)() != 0:
        return
    for path in (folder, *folder.rglob("*")):
        os.chown(path, NOBODY, NOBODY, follow_symlinks=False)


def _place(checkout: Path, installed: Path, upper: Path, path: str) -> bool:
    """Put the test file being checked over the installed folder when that holds something else,
    and say whether it could be done. The installed folder is only read, and never through a
    link, which could lead anywhere on this machine."""
    source = _ordinary_file(checkout, path)
    # A link in the installed folder would be hidden by the file laid over it, with its neighbours.
    if source is None or _through_link(installed, path):
        return False
    content = source.read_bytes()
    there = _ordinary_file(installed, path)
    try:
        if there is not None and there.read_bytes() == content:
            return True
    except OSError:
        # The install step took away the right to read it, so it is put there afresh.
        pass
    target = upper / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    _give_away(upper)
    return True


def _through_link(folder: Path, path: str) -> bool:
    """Whether any part of the path inside folder is a link, or cannot be looked at."""
    found = folder
    try:
        for part in Path(path).parts:
            found = found / part
            if found.is_symlink():
                return True
    except OSError:
        return True
    return False


def _ordinary_file(folder: Path, path: str) -> Path | None:
    """The file at path inside folder, or None when it is missing, reached through a link or
    cannot be looked at."""
    if _through_link(folder, path):
        return None
    try:
        return folder / path if (folder / path).is_file() else None
    except OSError:
        return None


def _remove(folder: Path) -> None:
    """Remove a folder, also when an install or a test took away the right to change parts of it."""
    with suppress(OSError):
        folder.chmod(stat.S_IRWXU)
    # Each folder is opened up before the walk goes into it.
    for path, folders, _ in os.walk(folder):
        for name in folders:
            inside = os.path.join(path, name)
            if not os.path.islink(inside):
                with suppress(OSError):
                    os.chmod(inside, stat.S_IRWXU)
    shutil.rmtree(folder, ignore_errors=True)
