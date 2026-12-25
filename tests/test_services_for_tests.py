"""A project's tests can use a database and other services, each started fresh."""

import json
import os
import signal
import subprocess
import sys
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path

import pytest

from vidhi.adapters import docker
from vidhi.adapters.processes import TimedOut
from vidhi.core.project import ProjectConfigError, parse_project
from vidhi.core.runners import Runner, Service
from vidhi.core.test_runs import FileRun
from vidhi.core.toml_text import Setting, set_setting
from vidhi.services import test_services
from vidhi.services.container_runs import ContainerRuns
from vidhi.services.images import age_warnings, missing_images
from vidhi.services.test_runner import CheckRun
from vidhi.services.test_settings import setup_problem

SETTINGS = """
[project]
id = "shop"
repository = "acme/shop"
owner_variable = "HARNESS_OWNER"
model = "sonnet"

[paths]

[roles]

[[runners]]
prefix = "tests/"
cwd = "."
command = ["python", "tests/test_db.py"]
junit = ["{junit}"]
"""
DIGEST = "@sha256:" + "a" * 64
POSTGRES = "postgres:16@sha256:8c56a5f8982cf54400049fdfa1887ac6c3894f9a3c2e1c96646a69a7b9751084"
DATABASE = Service(
    "db",
    POSTGRES,
    (("POSTGRES_HOST_AUTH_METHOD", "trust"),),
    ("pg_isready", "-h", "127.0.0.1"),
)


def _service(extra: str = "", image: str = f"postgres:16{DIGEST}") -> str:
    """The settings of one service."""
    return (
        f'\n[[runners.services]]\nname = "db"\nimage = "{image}"\nready = ["pg_isready"]\n{extra}'
    )


# Settings ----------------------------------------------------------------------------------------


@pytest.mark.spec065_AC1
def test_a_kind_of_test_names_its_services(tmp_path: Path) -> None:
    text = SETTINGS + _service('env = { POSTGRES_PASSWORD = "test-only" }\n')

    [runner] = parse_project(text, tmp_path).runners

    assert runner.services == (
        Service(
            "db",
            f"postgres:16{DIGEST}",
            (("POSTGRES_PASSWORD", "test-only"),),
            ("pg_isready",),
        ),
    )


@pytest.mark.spec065_AC6
@pytest.mark.parametrize(
    "extra",
    [
        'env = { GITHUB_TOKEN = "x" }\n',
        'env = { "A=B" = "x" }\n',
        "env = { A = 1 }\n",
    ],
)
def test_a_service_is_given_no_sign_in(tmp_path: Path, extra: str) -> None:
    with pytest.raises(ProjectConfigError):
        parse_project(SETTINGS + _service(extra), tmp_path)


@pytest.mark.spec065_AC1
@pytest.mark.parametrize(
    "tables",
    [
        '\n[[runners.services]]\nimage = "postgres:16"\nready = ["x"]\n',
        '\n[[runners.services]]\nname = "db"\nready = ["x"]\n',
        '\n[[runners.services]]\nname = "db"\nimage = "postgres:16"\n',
        '\n[[runners.services]]\nname = "db"\nimage = "-x"\nready = ["x"]\n',
        _service() + _service(),
    ],
)
def test_a_service_that_is_not_complete_is_refused(tmp_path: Path, tables: str) -> None:
    with pytest.raises(ProjectConfigError):
        parse_project(SETTINGS + tables, tmp_path)


@pytest.mark.spec065_AC8
def test_the_health_check_fails_a_service_image_with_no_digest(tmp_path: Path) -> None:
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "vidhi.yml").write_text(
        "uses: rsoman/vidhi-ai/.github/workflows/step.yml@v0.2.0\n", encoding="utf-8"
    )
    text = SETTINGS.replace('cwd = "."', f'cwd = "."\nimage = "python:3.12{DIGEST}"')
    project = parse_project(text + _service(image="postgres:16"), tmp_path)

    assert missing_images(tmp_path, project) == [
        'The service image "postgres:16" has no digest. Run the setup command (harness-init) to '
        "add it."
    ]


@pytest.mark.spec065_AC8
def test_an_old_service_image_is_warned_about(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import UTC, datetime

    from vidhi.adapters import registry

    old = registry.Build("sha256:" + "a" * 64, datetime(2000, 1, 1, tzinfo=UTC))
    monkeypatch.setattr(registry, "look_up", lambda image, **kw: old)

    [warning] = age_warnings(parse_project(SETTINGS + _service(), tmp_path))

    assert "postgres:16" in warning


# Running, without docker --------------------------------------------------------------------------


class Docker:
    """Stands in for docker, noting what was asked."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, **states: docker.State):
        """Every service runs and is ready, unless a state says otherwise."""
        self.calls: list[str] = []
        self.states = states
        self.ready = True
        monkeypatch.setattr(docker, "fetch", lambda image: "missing" not in image)
        monkeypatch.setattr(docker, "hold", self.hold)
        monkeypatch.setattr(docker, "start", self.start)
        monkeypatch.setattr(docker, "succeeds_in", lambda name, command, seconds: self.ready)
        monkeypatch.setattr(docker, "state", self.state)
        monkeypatch.setattr(docker, "remove", lambda name: self.calls.append(f"remove {name}"))
        monkeypatch.setattr(test_services, "READY_SECONDS", 1)

    def hold(self, image: str, user: str) -> str:
        """Start the holder."""
        self.calls.append("hold")
        return "holder"

    def start(self, holder: str, image: str, env: tuple[tuple[str, str], ...]) -> str:
        """Start a service."""
        self.calls.append(f"start {image}")
        return "db"

    def state(self, name: str) -> docker.State:
        """How the service is."""
        return self.states.get(name, docker.State(running=True))


@pytest.mark.spec065_AC7
@pytest.mark.parametrize(
    ("state", "ready", "image", "said"),
    [
        (
            docker.State(running=True),
            True,
            f"missing{DIGEST}",
            'The image of the service "db" could not be fetched, so no test was run. Check its '
            "name and digest.",
        ),
        (
            docker.State(running=True),
            False,
            f"postgres:16{DIGEST}",
            'The service "db" was not ready after 1 second, so no test was run. Check its ready '
            "command and its values.",
        ),
        (
            docker.State(running=False),
            True,
            f"postgres:16{DIGEST}",
            'The service "db" stopped, so no test was run. Check the values it starts with, and '
            "that no other service uses its port.",
        ),
        (
            docker.State(running=False, out_of_memory=True),
            True,
            f"postgres:16{DIGEST}",
            'The service "db" used more than 4 GB of memory, so no test was run.',
        ),
        (
            docker.State(running=True),
            True,
            "postgres:16",
            'The service image "postgres:16" has no digest. Run the setup command (harness-init) '
            "to add it.",
        ),
    ],
)
def test_a_service_that_fails_is_named_and_removed(
    monkeypatch: pytest.MonkeyPatch,
    state: docker.State,
    ready: bool,
    image: str,
    said: str,
) -> None:
    fake = Docker(monkeypatch, db=state)
    fake.ready = ready

    with test_services.running(
        (replace(DATABASE, image=image),), holder_image="img", user="1:1", seconds=60
    ) as services:
        assert services.problem == FileRun(False, problem=said)

    started = [call for call in fake.calls if call.startswith(("hold", "start"))]
    assert len([call for call in fake.calls if call.startswith("remove")]) == len(started)


@pytest.mark.spec065_AC7
def test_a_service_that_dies_during_the_test_gives_no_verdict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = Docker(monkeypatch)

    with test_services.running((DATABASE,), holder_image="img", user="1:1", seconds=60) as s:
        assert s.problem is None
        assert s.failed() is None
        fake.states["db"] = docker.State(running=False)
        failed = s.failed()

    assert failed
    assert "stopped" in failed.problem


@pytest.mark.spec065_AC5
def test_services_are_removed_when_the_run_is_interrupted(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Docker(monkeypatch)

    with (
        pytest.raises(KeyboardInterrupt),
        test_services.running((DATABASE,), holder_image="img", user="1:1", seconds=60),
    ):
        raise KeyboardInterrupt

    assert fake.calls[-2:] == ["remove db", "remove holder"]


@pytest.mark.spec065_AC9
def test_on_a_computer_no_service_is_started_and_the_test_gets_its_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Docker(monkeypatch)
    (tmp_path / "test_db.py").write_text(
        "import os, sys\nsys.exit(0 if os.environ.get('DB') == 'local' else 1)\n", encoding="utf-8"
    )
    runner = Runner(
        "./", ".", (sys.executable, "{path}"), env={"DB": "local"}, services=(DATABASE,)
    )

    with CheckRun() as check:
        run = check.run(tmp_path, runner, "test_db.py")

    assert run.passed
    assert fake.calls == []


# Real containers ----------------------------------------------------------------------------------

real = pytest.mark.skipif(
    sys.platform == "win32" or (not os.environ.get("CI") and not docker.available()),
    reason="needs Docker",
)
IMAGE = "python:3.12"

# Asks the database one thing, over its own network protocol.
PROBE = """
import json, os, socket, struct, sys
from pathlib import Path


def ask(sql):
    link = socket.create_connection(("localhost", 5432), timeout=10)
    body = struct.pack("!i", 196608) + b"user\\x00postgres\\x00database\\x00postgres\\x00\\x00"
    link.sendall(struct.pack("!i", len(body) + 4) + body)
    stream = link.makefile("rb")

    def read():
        kind = stream.read(1)
        size = struct.unpack("!i", stream.read(4))[0]
        return kind, stream.read(size - 4)

    while read()[0] != b"Z":
        pass
    query = sql.encode() + b"\\x00"
    link.sendall(b"Q" + struct.pack("!i", len(query) + 4) + query)
    seen = []
    while True:
        kind, data = read()
        seen.append((kind, data))
        if kind == b"Z":
            return seen


def reaches(address):
    try:
        socket.create_connection(address, timeout=3).close()
        return True
    except OSError:
        return False


rows = ask("select to_regclass('public.t')")
seen = {
    "there": any(k == b"D" and b"t" in d[2:] for k, d in rows),
    "written": any(
        k == b"D" and b"42" in d
        for k, d in ask("create table t (n int); insert into t values (42); select n from t")
    ),
    "website": reaches(("1.1.1.1", 443)),
    "env": sorted(os.environ),
}
body = "" if seen["written"] and not seen["there"] and not seen["website"] else "<failure/>"
Path(sys.argv[1]).write_text(
    f'<testsuite><testcase name="t">{body}<system-out>{json.dumps(seen)}</system-out>'
    "</testcase></testsuite>"
)
"""


def _repo(folder: Path) -> Path:
    """A committed repository holding the probe."""
    (folder / "tests").mkdir(parents=True)
    (folder / "tests" / "test_db.py").write_text(PROBE, encoding="utf-8")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "start"]):
        command = ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *args]
        subprocess.run(command, check=True, capture_output=True)
    return folder


def _left() -> str:
    """Every container and stored data of test runs still there."""
    containers = ["docker", "ps", "-aq", "--filter", "name=vidhi-test-"]
    volumes = ["docker", "volume", "ls", "-q", "--filter", "dangling=true"]
    return "".join(
        subprocess.run(c, capture_output=True, check=True, text=True).stdout
        for c in (containers, volumes)
    )


@real
@pytest.mark.spec065_AC1
@pytest.mark.spec065_AC3
@pytest.mark.spec065_AC4
@pytest.mark.spec065_AC5
def test_each_run_uses_a_fresh_database_and_reaches_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VIDHI_ISOLATE", "1")
    repo = _repo(tmp_path)
    runner = Runner(
        "tests/",
        ".",
        ("python", "tests/test_db.py", "{junit}"),
        image=IMAGE,
        services=(DATABASE,),
    )
    before = _left()

    with CheckRun() as check:
        first = check.run(repo, runner, "tests/test_db.py")
        second = check.run(repo, runner, "tests/test_db.py")

    for run in (first, second):
        assert run.report and "<failure/>" not in run.report, (run.problem, run.report)
        assert not json.loads(run.report.split("<system-out>")[1].split("</system-out>")[0])[
            "website"
        ]
    assert _left() == before


@real
@pytest.mark.spec065_AC7
def test_a_service_that_exits_at_once_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VIDHI_ISOLATE", "1")
    assert docker.fetch(IMAGE)
    command = ["docker", "inspect", "--format", "{{index .RepoDigests 0}}", IMAGE]
    pinned = subprocess.run(command, capture_output=True, check=True, text=True).stdout.strip()
    # The image's own command ends at once when nobody types at it.
    service = replace(DATABASE, image=pinned)
    runner = Runner("tests/", ".", ("true",), image=IMAGE, services=(service,))

    with CheckRun() as check:
        run = check.run(_repo(tmp_path), runner, "tests/test_db.py")

    assert 'The service "db" stopped' in run.problem


@pytest.mark.spec065_AC8
def test_a_digest_is_written_to_the_right_service(tmp_path: Path) -> None:
    other = _service(image="redis:7").replace('name = "db"', 'name = "queue"')
    text = SETTINGS + _service(image="postgres:16") + SETTINGS.split("[roles]")[1] + other

    changed = set_setting(text, Setting("runners.services", "image", f"redis:7{DIGEST}", number=1))

    [first, second] = parse_project(changed, tmp_path).runners
    assert first.services[0].image == "postgres:16"
    assert second.services[0].image == f"redis:7{DIGEST}"


# Found in review ----------------------------------------------------------------------------------


def _commands(monkeypatch: pytest.MonkeyPatch, *, ends: type[BaseException] | None = None):
    """Every docker command run; ends makes a detached start be interrupted."""
    seen: list[list[str]] = []

    def run_limited(command: list[str], **options: object) -> int:
        """Note the command."""
        seen.append(command)
        if ends and "--detach" in command:
            raise ends
        return 0

    monkeypatch.setattr(docker, "run_limited", run_limited)
    return seen


@pytest.mark.spec065_AC6
def test_a_service_is_limited_and_given_nothing_of_the_machine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _commands(monkeypatch)

    docker.start("holder", "img", (("A", "1"),))

    [command] = seen
    for part in ("--network container:holder", "--memory 4g", "--pids-limit 512", "--env A=1"):
        assert part in " ".join(command)
    for word in ("--privileged", "--volume", "--mount", "--cap-add", "--device"):
        assert word not in command


@pytest.mark.spec065_AC5
def test_a_start_that_is_interrupted_leaves_no_container(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _commands(monkeypatch, ends=KeyboardInterrupt)

    with pytest.raises(KeyboardInterrupt):
        docker.start("holder", "img", ())

    assert seen[-1][:3] == ["docker", "rm", "--force"]


@pytest.mark.spec065_AC5
@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such request")
def test_a_request_to_end_during_the_wait_still_removes_everything(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = Docker(monkeypatch)
    monkeypatch.setattr(
        docker, "succeeds_in", lambda *args: signal.raise_signal(signal.SIGTERM) or False
    )

    with (
        pytest.raises(SystemExit),
        test_services.running((DATABASE,), holder_image="img", user="1:1", seconds=60),
    ):
        pass

    assert fake.calls[-2:] == ["remove db", "remove holder"]


def _container_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake: Docker, run: object
) -> list[FileRun]:
    """Prepare and run one file of a kind with a database, with docker stood in for."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_db.py").write_text("", encoding="utf-8")
    monkeypatch.setattr("vidhi.services.container_runs.export_commit", lambda *args: None)
    monkeypatch.setattr(docker, "run", run)
    monkeypatch.setattr(docker, "available", lambda: True)
    monkeypatch.setattr(docker, "overlay", lambda *folders: nullcontext("volume"))
    runner = Runner("tests/", ".", ("t", "{path}"), install=("i",), services=(DATABASE,))
    runs = ContainerRuns("img")
    try:
        problem = runs.prepare(tmp_path, runner, seconds=60)
        return [problem or runs.run_file(tmp_path, runner, "tests/test_db.py", seconds=60)]
    finally:
        runs.close()


@pytest.mark.spec065_AC2
def test_installing_runs_without_services_and_the_test_runs_with_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Docker(monkeypatch)

    def run(box: docker.Box, seconds: int) -> docker.Ran:
        """Note what the container could reach."""
        fake.calls.append(f"run shares={box.shares}")
        return docker.Ran(0)

    _container_run(tmp_path, monkeypatch, fake, run)

    assert fake.calls[0] == "run shares="
    assert fake.calls[1:4] == ["hold", f"start {POSTGRES}", "run shares=holder"]


@pytest.mark.spec065_AC7
@pytest.mark.parametrize("hangs", [False, True])
def test_a_service_that_dies_while_the_test_runs_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hangs: bool
) -> None:
    fake = Docker(monkeypatch)

    def run(box: docker.Box, seconds: int) -> docker.Ran:
        """The install ends well; the service dies during the test."""
        if box.shares:
            fake.states["db"] = docker.State(running=False)
            if hangs:
                raise TimedOut
        return docker.Ran(0)

    [result] = _container_run(tmp_path, monkeypatch, fake, run)

    assert 'The service "db" stopped' in result.problem


@pytest.mark.spec065_AC8
def test_a_service_with_no_digest_is_refused_before_anything_is_installed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = Docker(monkeypatch)
    ran: list[docker.Box] = []
    monkeypatch.setattr(docker, "run", lambda box, seconds: ran.append(box) or docker.Ran(0))
    monkeypatch.setattr("vidhi.services.container_runs.export_commit", lambda *args: None)
    service = replace(DATABASE, image="postgres:16")
    runner = Runner("tests/", ".", ("t",), services=(service,))
    runs = ContainerRuns("img")
    try:
        problem = runs.prepare(tmp_path, runner, seconds=60)
    finally:
        runs.close()

    assert problem and "has no digest" in problem.problem
    assert ran == [] and fake.calls == []


@pytest.mark.spec065_AC8
def test_a_team_step_does_not_start_with_a_service_image_that_cannot_be_had(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    Docker(monkeypatch)
    text = SETTINGS.replace('cwd = "."', f'cwd = "."\nimage = "python:3.12{DIGEST}"')
    project = parse_project(text + _service(image=f"missing{DIGEST}"), tmp_path)
    monkeypatch.setattr("vidhi.services.test_settings.uses_containers", lambda: True)
    monkeypatch.setattr("vidhi.services.test_settings.settings_for_tests", lambda p: project)
    monkeypatch.setattr(docker, "available", lambda: True)
    monkeypatch.setattr(docker, "has_git", lambda image: True)

    assert 'The image of the service "db" could not be fetched' in (
        setup_problem("tests", project) or ""
    )


@pytest.mark.spec065_AC10
def test_the_guides_example_can_be_pasted_as_it_is(tmp_path: Path) -> None:
    guide = (Path(__file__).parents[1] / "docs" / "setup-guide.md").read_text(encoding="utf-8")
    section = guide.split("### A database or another service")[1]
    example = section.split("```toml\n")[1].split("```")[0]

    [runner] = parse_project(SETTINGS.split("[[runners]]")[0] + example, tmp_path).runners

    assert runner.services[0].name == "db"
    assert runner.install


@pytest.mark.spec063_AC9
def test_a_late_report_of_no_memory_is_still_heard(monkeypatch: pytest.MonkeyPatch) -> None:
    """Docker can say a moment after a container ended that it ran out of memory."""
    _commands(monkeypatch)
    monkeypatch.setattr(docker, "run_limited", lambda command, **options: 137)
    answers = [False, False, True]
    monkeypatch.setattr(docker, "state", lambda name: docker.State(False, answers.pop(0)))

    ran = docker.run(docker.Box("img", ("t",), (), "/", "/", "1:1"), 60)

    assert ran == docker.Ran(137, out_of_memory=True)
