"""What is checked before a team step that can run tests, and which settings the tests run by."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from vidhi.adapters import docker
from vidhi.config.wiring import uses_containers
from vidhi.core.claude_sign_in import SignIn
from vidhi.core.github import GitHubError
from vidhi.core.project import Project, ProjectConfigError, Runner, parse_project
from vidhi.core.steps import STEP_ROLES, TEST_STEPS
from vidhi.core.test_runs import NO_CONTAINERS, NO_IMAGE
from vidhi.services.run_step import ClaudeRun, run_step
from vidhi.services.team_env import team_env
from vidhi.services.test_settings import SettingsForTestsError, settings_for_tests, setup_problem

PINNED = "python:3.12@sha256:" + "a" * 64
SETTINGS = """
[project]
id = "demo"
repository = "acme/demo"
owner_variable = "DEMO_OWNER"
model = "sonnet"
[paths]
tests = ["tests/"]
[roles.engineer]
write = ["src/"]
[[runners]]
prefix = "tests/"
cwd = "."
command = ["pytest", "{path}"]
"""


def _project(image: str = PINNED, *, own: str = "") -> Project:
    """A project with one runner, its default image and perhaps one of the runner's own."""
    runner = Runner("tests/", ".", ("pytest", "{path}"), image=own)
    project = parse_project(SETTINGS, Path("."))
    return replace(project, test_image=image, runners=(runner,))


@pytest.fixture
def on_github(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests run in containers, as on GitHub."""
    monkeypatch.setenv("VIDHI_ISOLATE", "1")


def _default_branch(monkeypatch: pytest.MonkeyPatch, project: Project) -> None:
    """Let the default branch hold these settings."""
    monkeypatch.setattr("vidhi.services.test_settings.settings_for_tests", lambda given: project)


def _docker(
    monkeypatch: pytest.MonkeyPatch,
    *,
    available: bool = True,
    fetch: bool = True,
    git: bool = True,
) -> list[str]:
    """Stand in for docker and note which images were fetched."""
    fetched: list[str] = []
    monkeypatch.setattr("vidhi.adapters.docker.available", lambda: available)
    monkeypatch.setattr("vidhi.adapters.docker.fetch", lambda image: fetched.append(image) or fetch)
    monkeypatch.setattr("vidhi.adapters.docker.has_git", lambda image: git)
    return fetched


@pytest.mark.spec063_AC6
def test_a_runner_may_name_its_own_image_and_install_command() -> None:
    """The settings hold one image for all tests and one per kind of test."""
    text = SETTINGS + 'image = "node:22"\ninstall = ["npm", "ci"]\n[tests]\nimage = "python:3.12"\n'

    project = parse_project(text, Path("."))

    assert project.test_image == "python:3.12"
    assert (project.runners[0].image, project.runners[0].install) == ("node:22", ("npm", "ci"))


@pytest.mark.spec063_AC6
def test_an_image_that_reads_as_a_docker_option_is_refused() -> None:
    """A name starting with a dash never reaches the docker command."""
    with pytest.raises(ProjectConfigError):
        parse_project(SETTINGS + '[tests]\nimage = "--privileged"\n', Path("."))


@pytest.mark.spec063_AC6
@pytest.mark.spec063_AC7
@pytest.mark.parametrize(
    ("image", "said"),
    [
        ("", NO_IMAGE),
        (
            "python:3.12",
            'The test image "python:3.12" has no digest. Run the setup command (harness-init) '
            "to add it.",
        ),
    ],
)
def test_a_step_without_a_pinned_image_does_not_start(
    monkeypatch: pytest.MonkeyPatch, on_github: None, image: str, said: str
) -> None:
    """A missing image or digest is said before any work, and nothing is fetched."""
    _default_branch(monkeypatch, _project(image))
    fetched = _docker(monkeypatch)

    assert setup_problem("tests", _project()) == said
    assert not fetched


@pytest.mark.spec063_AC8
@pytest.mark.parametrize(
    ("broken", "said"),
    [
        ({"available": False}, NO_CONTAINERS),
        (
            {"fetch": False},
            "The test image python:3.12 could not be fetched, so no test was run. Check its name "
            "and digest.",
        ),
        (
            {"git": False},
            "The test image python:3.12 has no git, so no test was run. Name an image that has it.",
        ),
    ],
)
def test_a_step_that_cannot_run_containers_says_why(
    monkeypatch: pytest.MonkeyPatch, on_github: None, broken: dict[str, bool], said: str
) -> None:
    """Each thing that stops containers has its own message."""
    _default_branch(monkeypatch, _project())
    _docker(monkeypatch, **broken)

    assert setup_problem("fix", _project()) == said


@pytest.mark.spec063_AC6
@pytest.mark.spec063_AC7
def test_every_kind_of_test_needs_its_image(
    monkeypatch: pytest.MonkeyPatch, on_github: None
) -> None:
    """A second runner with an image of its own that has no digest stops the step."""
    good = _project()
    second = Runner("web/", ".", ("npm",), image="node:22")
    _default_branch(monkeypatch, replace(good, runners=(*good.runners, second)))
    _docker(monkeypatch)

    assert '"node:22" has no digest' in str(setup_problem("tests", good))


@pytest.mark.spec063_AC2
@pytest.mark.parametrize(
    ("variables", "used"),
    [({}, False), ({"GITHUB_ACTIONS": "true"}, True), ({"VIDHI_ISOLATE": "1"}, True)],
)
def test_tests_run_in_containers_on_github_and_in_its_team_runs(
    monkeypatch: pytest.MonkeyPatch, variables: dict[str, str], used: bool
) -> None:
    """Either sign of GitHub is enough."""
    for name, value in variables.items():
        monkeypatch.setenv(name, value)

    assert uses_containers() is used


@pytest.mark.spec063_AC7
def test_a_step_with_no_image_starts_no_claude(
    monkeypatch: pytest.MonkeyPatch, on_github: None
) -> None:
    """The step itself stops, before anything is read and before Claude runs."""
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "made-up")
    _default_branch(monkeypatch, _project(""))

    def never(*args: object) -> None:
        """Fail the test if Claude is started."""
        raise AssertionError("Claude was started")

    context = SimpleNamespace(project=_project(), github=None)

    outcome = run_step("tests", 7, cast(Any, context), ClaudeRun(cast(Any, never)))

    assert (outcome.code, outcome.stderr.strip()) == (1, NO_IMAGE)


@pytest.mark.spec063_AC2
@pytest.mark.parametrize("network", [False, True])
def test_a_container_is_started_with_every_limit(
    monkeypatch: pytest.MonkeyPatch, network: bool
) -> None:
    """The whole docker command line: nothing more is given to the container, and nothing less."""
    ran: list[list[str]] = []
    monkeypatch.setattr(docker, "run_limited", lambda command, **kw: ran.append(command) or 1)
    monkeypatch.setattr(docker, "_out_of_memory", lambda name: False)
    folders = ((Path("/x"), "/work"),)
    box = docker.Box(PINNED, ("pytest", "a.py"), folders, "/work", "/home/run", "7:8", network)

    docker.run(box, 5)

    name = ran[0][3]
    offline = [] if network else ["--network", "none"]
    assert ran[0] == [
        "docker", "run", "--name", name, "--user", "7:8", "--pids-limit", "512",
        "--memory", "4g", "--memory-swap", "4g", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", *offline, "--volume", f"{Path('/x')}:/work",
        "--env", "HOME=/home/run", "--workdir", "/work", "--entrypoint", "sh",
        PINNED, "-c", docker.KEEP_AFTER_KILL, "sh", "pytest", "a.py",
    ]  # fmt: skip
    assert ran[1] == ["docker", "rm", "--force", "--volumes", name]


@pytest.mark.spec063_AC7
def test_only_steps_that_can_run_tests_are_stopped(
    monkeypatch: pytest.MonkeyPatch, on_github: None
) -> None:
    """The eight team steps of the spec are checked, and no other."""
    _default_branch(monkeypatch, _project(""))
    _docker(monkeypatch)

    stopped = {step for step in STEP_ROLES if setup_problem(step, _project())}

    assert stopped == set(TEST_STEPS)
    assert stopped == {
        "tests", "bug-repro", "review-tests", "triage", "fix", "review", "qa", "bug-check"
    }  # fmt: skip


@pytest.mark.spec063_AC7
def test_on_this_computer_nothing_is_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    """A team run on the owner's computer needs no image."""
    _docker(monkeypatch, available=False)

    assert setup_problem("tests", _project("")) is None


@pytest.mark.spec063_AC5
def test_the_settings_come_from_the_repository_github_names(
    monkeypatch: pytest.MonkeyPatch, on_github: None
) -> None:
    """A branch that names another repository does not decide where the settings are read."""
    asked: list[str] = []

    class Branch:
        """Stands in for GitHub."""

        def get_text(self, address: str) -> str:
            """Note the address and give the settings."""
            asked.append(address)
            return SETTINGS

    monkeypatch.setenv("GITHUB_REPOSITORY", "acme/real")
    monkeypatch.setattr("vidhi.services.test_settings.client_for", lambda project: Branch())

    settings_for_tests(_project())

    assert asked == ["/repos/acme/real/contents/.harness/project.toml"]


@pytest.mark.spec063_AC5
@pytest.mark.parametrize("answer", [None, "not settings", GitHubError("403")])
def test_settings_that_cannot_be_read_stop_the_step(
    monkeypatch: pytest.MonkeyPatch, on_github: None, answer: str | Exception | None
) -> None:
    """The branch's own settings are never used in their place."""

    class Branch:
        """Stands in for GitHub."""

        def get_text(self, address: str) -> str | None:
            """Give the answer, or fail with it."""
            if isinstance(answer, Exception):
                raise answer
            return answer

    monkeypatch.setattr("vidhi.services.test_settings.client_for", lambda project: Branch())

    with pytest.raises(SettingsForTestsError):
        settings_for_tests(_project())
    assert "default branch could not be read" in str(setup_problem("tests", _project()))


@pytest.mark.spec063_AC2
@pytest.mark.parametrize(("github", "isolated"), [("true", True), ("", False)])
def test_a_team_run_started_on_github_keeps_its_tests_in_containers(
    github: str, isolated: bool
) -> None:
    """The team run is told it is on GitHub, and may wait long enough for a full check."""
    source = {"PATH": "", "GITHUB_ACTIONS": github, "GITHUB_REPOSITORY": "acme/demo"}

    with team_env(source, _project(), role="engineer", model="sonnet", sign_in=SignIn()) as env:
        assert ("VIDHI_ISOLATE" in env) is isolated
        assert ("GITHUB_REPOSITORY" in env) is isolated
        assert env["BASH_DEFAULT_TIMEOUT_MS"] == env["BASH_MAX_TIMEOUT_MS"] == "1800000"
