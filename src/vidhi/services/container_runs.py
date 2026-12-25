"""Runs a project's test files in containers: a copy of the code for each kind of test, installed
once, then one container without network for each file."""

import os
import shutil
import stat
import tempfile
from contextlib import suppress
from dataclasses import dataclass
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
    NO_VERDICT_FROM,
    NOT_A_TEST_FILE,
    NOT_COPIED,
    NOT_RUN,
    OUT_OF_MEMORY,
    FileRun,
    stopped_file,
)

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

    def close(self) -> None:
        """Remove every copy, home and report folder."""
        _remove(self._root)

    def prepare(self, checkout: Path, runner: Runner, *, seconds: int) -> FileRun | None:
        """Copy the checked-out commit and install what its tests need, once for each kind of test.
        Returns why that failed, or None."""
        key = (checkout, runner)
        if key not in self._copies:
            self._copies[key] = self._install(checkout, runner, seconds)
        return self._copies[key].problem

    def run_file(self, checkout: Path, runner: Runner, path: str, *, seconds: int) -> FileRun:
        """Run one test file of a prepared checkout in its own container."""
        copy = self._copies[(checkout, runner)]
        # Each file gets its own copy, so what one test writes is not run for the next.
        folder = self._folder("file")
        try:
            shutil.copytree(
                copy.folder, folder, symlinks=True, ignore=_special_files, dirs_exist_ok=True
            )
            _give_away(folder)
            if not _place(checkout, folder, path):
                return FileRun(False, problem=NOT_A_TEST_FILE.format(path=path))
            return self._test(folder, runner, path, seconds)
        except OSError:
            return FileRun(False, problem=NOT_COPIED)
        finally:
            _remove(folder)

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

    def _test(self, folder: Path, runner: Runner, path: str, seconds: int) -> FileRun:
        """Run one file without network and read its report."""
        home, report = self._folder("home"), self._folder("report")
        relative = Path(path).relative_to(runner.cwd).as_posix()
        command = tuple(
            part.replace("{path}", relative).replace("{junit}", f"{REPORT}/report.xml")
            for part in (*runner.command, *runner.junit)
        )
        folders = ((folder, WORK), (home, HOME), (report, REPORT))
        try:
            ran = docker.run(self._box(runner, command, folders), seconds)
        except TimedOut:
            return stopped_file(seconds)
        if ran.out_of_memory:
            return FileRun(False, problem=OUT_OF_MEMORY)
        # From here to the end: a run that never judged the test must not count as a failing test.
        if _docker_failed(ran.code):
            return FileRun(False, problem=NO_CONTAINERS)
        if ran.code >= NO_VERDICT_FROM:
            return FileRun(False, problem=NOT_RUN)
        result = read_report(ran.code == 0, report / "report.xml")
        if ran.code and runner.junit and result.report is None and not result.problem:
            return FileRun(False, problem=NOT_RUN)
        return result

    def _box(
        self,
        runner: Runner,
        command: tuple[str, ...],
        folders: tuple[tuple[Path, str], ...],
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


def _docker_failed(code: int) -> bool:
    """Whether a container ended badly because of docker itself, not what ran in it."""
    return code == DOCKER_FAILED or (code != 0 and not docker.available())


def _special_files(folder: str, names: list[str]) -> list[str]:
    """The pipes, sockets and devices in a folder, which cannot be copied."""
    kinds = (stat.S_ISREG, stat.S_ISDIR, stat.S_ISLNK)
    modes = {name: os.lstat(os.path.join(folder, name)).st_mode for name in names}
    return [name for name, mode in modes.items() if not any(kind(mode) for kind in kinds)]


def _remove(folder: Path) -> None:
    """Remove a folder, also when an install or a test took away the right to change parts of it."""
    for path, _, _ in os.walk(folder):
        with suppress(OSError):
            os.chmod(path, stat.S_IRWXU)
    shutil.rmtree(folder, ignore_errors=True)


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


def _place(checkout: Path, folder: Path, path: str) -> bool:
    """Put the test file being checked into the copy, as the checkout holds it, and say whether it
    could be done. It never writes through a link, which could lead anywhere on this machine."""
    try:
        source, target = checkout, folder
        for part in Path(path).parts:
            source, target = source / part, target / part
            if source.is_symlink() or target.is_symlink():
                return False
        if not source.is_file() or (target.exists() and not target.is_file()):
            return False
        content = source.read_bytes()
        if not target.exists() or target.read_bytes() != content:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.unlink(missing_ok=True)
            target.write_bytes(content)
            _give_away(target)
    except OSError:
        # The install step or an earlier test took away the right to reach the file.
        return False
    return True
