"""Steps for features/early_check.feature. Runs real pytest; GitHub is an in-memory stand-in."""

import importlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import git
from tests.fakes import FakeGitHub
from vidhi.adapters.door import Allowed, open_door
from vidhi.core.box_commands import (
    NEEDS_COMMITS,
    BoxAnswer,
    BoxCall,
    command_refusal,
    takes_input,
)
from vidhi.core.claude_sign_in import SUBSCRIPTION
from vidhi.core.context import PrContext
from vidhi.core.github import GitHubError
from vidhi.core.project import load_project
from vidhi.core.test_runs import (
    INSTALL_FAILED,
    INSTALL_SECONDS,
    NO_CONTAINERS,
    OUT_OF_MEMORY,
    FileRun,
    stopped_file,
)
from vidhi.services.box_commands import HostCommands
from vidhi.services.new_tests import check_new_tests
from vidhi.services.test_settings import SettingsForTestsError

from ..test_door import MADE_UP

scenarios("early_check.feature")

TEST_COMMAND = [sys.executable, "-m", "pytest", "-q", "{path}"]
RUNNER = f"""
[[runners]]
prefix = "tests/"
cwd = "."
command = {json.dumps(TEST_COMMAND)}
junit = ["--junitxml", "{{junit}}"]
"""
BODIES = {
    "fails an assertion": "def test_it():\n    assert 1 == 2\n",
    "already passes": "def test_it():\n    assert True\n",
    "is skipped": "import pytest\n\n\n@pytest.mark.skip\ndef test_it():\n    assert False\n",
    "stops on a missing part": "def test_it():\n    object().missing\n",
    "never ends": "import time\n\n\ndef test_it():\n    time.sleep(60)\n",
}
SPEC = "# 001: Example\n\n## Acceptance criteria\n\n- **AC1** It works.\n"
MORE = "- **AC2** It also works.\n- **AC3** It feels good. Not testable by a scenario: taste.\n"
SCENARIO = "@spec-001\nFeature: Example\n\n  @AC1\n  Scenario: It works\n    Given x\n"
CLEAN = (
    "Checked {}. Every criterion that needs a scenario has one tagged, and every new test fails "
    "as expected. The test review judges whether each test is a good one."
)


@dataclass
class World:
    """One scenario's repository, GitHub and what was said."""

    repo: Path
    base: str
    github: FakeGitHub = field(default_factory=FakeGitHub)
    code: object = None
    said: str = ""
    before: tuple[str, str, int] = ("", "", 0)
    asked: list[BoxCall] = field(default_factory=list[BoxCall])
    ran: list[str] = field(default_factory=list[str])

    def commit(self, path: str, body: str) -> None:
        """Write one file and commit it."""
        self.write(path, body)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", f"add {path}")

    def write(self, path: str, body: str) -> None:
        """Write one file."""
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")


@pytest.fixture
def world(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    """A repository with a pytest runner, committed as the PR's base."""
    settings = git_repo / ".harness" / "project.toml"
    settings.write_text(settings.read_text(encoding="utf-8") + RUNNER, encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "base")
    for name in ("GITHUB_ACTIONS", "VIDHI_ISOLATE", "VIDHI_DOOR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(git_repo)
    return World(git_repo, git(git_repo, "rev-parse", "HEAD"))


@given("a PR with a spec of one criterion and a scenario tagged for it")
def covered(world: World) -> None:
    """The PR delivers a spec and its one scenario."""
    world.commit("specs/001-example.md", SPEC)
    world.commit("backend/tests/example.feature", SCENARIO)
    world.github.base_sha = world.base


@given(parsers.parse('a new test file "{path}" whose test {behaviour}'))
def new_test(world: World, path: str, behaviour: str) -> None:
    """The PR adds a test file with one test."""
    world.commit(path, BODIES[behaviour])


@given("the spec also has a criterion with no scenario and one not testable by a scenario")
def more_criteria(world: World) -> None:
    """Add AC2, which has no scenario, and AC3, which needs none."""
    world.commit("specs/001-example.md", SPEC + MORE)


@given("a scenario tagged with a criterion the spec does not have")
def unknown_tag(world: World) -> None:
    """Add a scenario tagged @AC99."""
    world.commit(
        "backend/tests/example.feature", SCENARIO + "\n  @AC99\n  Scenario: Odd\n    Given x\n"
    )


@given("one file is changed and another added without committing them")
def uncommitted(world: World) -> None:
    """One tracked file differs and one new file exists."""
    world.write("specs/001-example.md", SPEC + "\nchanged\n")
    world.write("tests/stub.py", "x = 1\n")


@given("any test run is noted")
def note_runs(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep each test run instead of making it."""

    def run(*_: object, **__: object) -> FileRun:
        """Note the run and pass nothing back."""
        world.ran.append("test")
        return FileRun(False)

    monkeypatch.setattr("vidhi.services.test_runner.run_file", run)


@given("a file git ignores and a changed file in the settings folder")
def ignored(world: World) -> None:
    """Neither counts as work to commit."""
    world.commit(".gitignore", "*.log\n")
    world.write("run.log", "noise\n")
    settings = world.repo / ".harness" / "project.toml"
    settings.write_text(settings.read_text(encoding="utf-8") + "# note\n", encoding="utf-8")


def _runs(monkeypatch: pytest.MonkeyPatch, result: FileRun) -> None:
    """Every test run ends like this, without running anything."""
    monkeypatch.setattr("vidhi.services.test_runner.run_file", lambda *_, **__: result)


@given("containers are not available")
def no_containers(monkeypatch: pytest.MonkeyPatch) -> None:
    """The run says Docker is missing."""
    _runs(monkeypatch, FileRun(False, problem=NO_CONTAINERS))


@given("the install command fails")
def install_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """The run says installing failed."""
    _runs(monkeypatch, FileRun(False, problem=INSTALL_FAILED))


@given("the test run uses too much memory")
def too_much_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    """The run is stopped for its memory."""
    _runs(monkeypatch, FileRun(False, problem=OUT_OF_MEMORY))


@given("the report is never written")
def no_report(monkeypatch: pytest.MonkeyPatch) -> None:
    """The run ends with no report."""
    _runs(monkeypatch, FileRun(False))


def _install(monkeypatch: pytest.MonkeyPatch, result: FileRun) -> None:
    """Tests run in containers, and installing what they need ends like this."""

    class Containers:
        """Stands in for the containers."""

        def __init__(self, image: str) -> None:
            """Take the image and do nothing."""

        def prepare(self, *_: object, **__: object) -> FileRun:
            """End installing as the scenario says."""
            return result

        def close(self) -> None:
            """Nothing to remove."""

    monkeypatch.setattr("vidhi.services.test_runner.uses_containers", lambda: True)
    monkeypatch.setattr("vidhi.services.test_runner.ContainerRuns", Containers)


@given("the install runs out of time")
def install_too_long(monkeypatch: pytest.MonkeyPatch) -> None:
    """Installing is stopped at its own limit."""
    _install(monkeypatch, stopped_file(INSTALL_SECONDS))


@given("the install runs out of memory")
def install_too_big(monkeypatch: pytest.MonkeyPatch) -> None:
    """Installing is stopped for its memory."""
    _install(monkeypatch, FileRun(False, problem=OUT_OF_MEMORY))


@given("GitHub cannot be read")
def github_down(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reading the PR fails."""

    def fail(_: int) -> None:
        """Refuse to read the PR."""
        raise GitHubError("GitHub is down")

    monkeypatch.setattr(world.github, "pull_request", fail)


@given("the settings for tests cannot be read")
def unreadable(monkeypatch: pytest.MonkeyPatch) -> None:
    """The default branch's settings cannot be had."""

    def refuse(_: object) -> None:
        """Say the settings cannot be read."""
        raise SettingsForTestsError("The project settings could not be read, so no test was run.")

    monkeypatch.setattr("vidhi.services.red_check.settings_for_tests", refuse)


@given("the whole check is out of time")
def out_of_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """The check has no seconds left."""
    monkeypatch.setattr("vidhi.services.test_runner.CHECK_SECONDS", 0)


@given(parsers.parse("the time limit for one test file is {seconds:d} seconds"))
def short_limit(monkeypatch: pytest.MonkeyPatch, seconds: int) -> None:
    """One file may run only this long."""
    monkeypatch.setattr("vidhi.services.test_runner.FILE_SECONDS", seconds)


@given("the PR's base commit is not in the clone")
def missing_base(world: World) -> None:
    """GitHub names a commit this clone lacks."""
    world.github.base_sha = "0" * 40


def state_of(world: World) -> tuple[str, str, int]:
    """The commit, the changed files and the number of comments."""
    head = git(world.repo, "rev-parse", "HEAD")
    return head, git(world.repo, "status", "--porcelain"), len(world.github.stored)


@when("the engineer runs the early check")
def early_check(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Run the command as the tests step does, and keep what it said."""
    command = importlib.import_module("vidhi.cli.new_tests")
    monkeypatch.setattr(command, "client_for", lambda _: world.github)
    monkeypatch.setattr(sys, "argv", ["harness-new-tests", "check", "7"])
    world.before = state_of(world)
    with pytest.raises(SystemExit) as ended:
        command.main()
    out = capsys.readouterr()
    world.code, world.said = ended.value.code, out.out + out.err


@when("the tests step's own check runs on the same commit")
def own_check(world: World) -> None:
    """Run the check the harness runs after the step."""
    project = load_project(world.repo)
    context = PrContext(project, world.github, frozenset(), frozenset({"vidhi-ai[bot]"}))
    outcome = check_new_tests(context, 7, world.repo)
    world.ran = [str(outcome.code)]


@when("the container asks for the early check")
def container_asks(world: World) -> None:
    """The request the stand-in sends."""
    world.asked = [BoxCall("harness-new-tests", ("check", "7"), "", "work", "", b"")]


@when("the harness is asked outside the container to run the early check")
def run_outside(world: World) -> None:
    """The harness runs its own command in a copy of the step's commit, with no token."""
    env = {"PATH": "/usr/bin:/bin"}
    host = HostCommands(world.repo, "engineer", world.base, env)
    answer = host(BoxCall("harness-new-tests", ("check", "7"), "", "", "", b""))
    world.code, world.said = answer.code, answer.out + answer.err


@when("the engineer asks for the early check from inside the container")
def from_inside(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """Run the container's stand-in against a door that records what it is asked."""
    if sys.platform == "win32":
        pytest.skip("the container runs on Linux")
    client = importlib.import_module("vidhi.cli.box_client")
    door = tmp_path_factory.mktemp("d") / "door"
    monkeypatch.setenv("VIDHI_DOOR", str(door))
    monkeypatch.setattr(sys, "argv", ["box", "harness-new-tests", "check", "7"])

    def run(call: BoxCall) -> BoxAnswer:
        """Keep the request and answer."""
        world.asked.append(call)
        return BoxAnswer(0, "", "")

    with open_door(door, Allowed((), SUBSCRIPTION, MADE_UP, run)), pytest.raises(SystemExit) as end:
        client.main()
    out = capsys.readouterr()
    world.code, world.said = end.value.code, out.out + out.err


def _under(said: str, heading: str) -> str:
    """The text that follows a heading, up to the next one."""
    assert heading in said, said
    return said.split(heading, 1)[1].split("\n\nTo fix:", 1)[0]


@then(parsers.parse('it ends with {code:d} and lists "{line}" under "To fix:"'))
def listed(world: World, code: int, line: str) -> None:
    """The line is among the things to fix."""
    assert world.code == code, world.said
    assert f"- {line}" in _under(world.said, "To fix:"), world.said


@then(parsers.parse('it ends with 1 and names AC2 and the tag "{tag}" but not AC3'))
def gaps(world: World, tag: str) -> None:
    """The missing criterion and the unknown tag are named."""
    assert world.code == 1, world.said
    fix = _under(world.said, "To fix:")
    assert "Criteria with no tagged scenario:" in fix and "- AC2:" in fix, world.said
    assert "Tags the spec does not have:" in fix and tag in fix, world.said
    assert "AC3" not in fix, world.said


@then("every problem the early check listed is in the comments of the step's check")
def same_problems(world: World) -> None:
    """Both say the same."""
    listed_lines = [line for line in world.said.splitlines() if line.startswith("- ")]
    assert any("tests/test_new.py" in line for line in listed_lines), world.said
    assert any(line.startswith("- AC2:") for line in listed_lines), world.said
    comments = "\n".join(comment.body for comment in world.github.stored)
    assert all(line in comments for line in listed_lines), comments


@then("it ends with 0 and says the commit is clean")
def clean(world: World) -> None:
    """The exact sentence, with the commit."""
    head = git(world.repo, "rev-parse", "HEAD")[:7]
    assert (world.code, world.said.strip()) == (0, CLEAN.format(head)), world.said


@then("the PR has no new comment and no file differs from before")
def untouched(world: World) -> None:
    """Nothing was posted or changed."""
    assert (world.code, state_of(world)) == (1, world.before), world.said


@then(parsers.parse('it ends with 1, says "{words}" and names both'))
def names_both(world: World, words: str) -> None:
    """Both uncommitted files are listed."""
    assert world.code == 1, world.said
    assert words in world.said, world.said
    assert "specs/001-example.md" in world.said and "tests/stub.py" in world.said, world.said


@then("no test was run")
def nothing_ran(world: World) -> None:
    """Nothing about a test is said."""
    assert (world.ran, "test_new.py" in world.said) == ([], False), world.said


@then(parsers.parse('it ends with 2 and says "{words}" under "Not judged:" with "{advice}"'))
def not_judged(world: World, words: str, advice: str) -> None:
    """The reason and what to do about it are on one line."""
    assert world.code == 2, world.said
    lines = _under(world.said, "Not judged:").splitlines()
    assert any(words in line and line.endswith(advice) for line in lines), world.said


@then(parsers.parse('it ends with 1 and lists under "To fix:" a test of each of:'))
def each_file(world: World, datatable: list[list[str]]) -> None:
    """Each broken file has its line."""
    assert world.code == 1, world.said
    fix = _under(world.said, "To fix:")
    assert all(f"- {row[0]}::test_it:" in fix for row in datatable[1:]), world.said


@then(parsers.parse('"{test}" is still listed under "To fix:"'))
def broken_still_listed(world: World, test: str) -> None:
    """A broken test is listed although something else was not judged."""
    assert f"- {test}:" in _under(world.said, "To fix:"), world.said


@then('AC2 is still listed under "To fix:"')
def still_listed(world: World) -> None:
    """What could be judged is listed too."""
    assert "- AC2:" in _under(world.said, "To fix:"), world.said


@then("the harness accepts it and takes the container's commits")
def accepted(world: World) -> None:
    """The command is on the lists the harness reads."""
    call = world.asked[0]
    assert command_refusal(call) == ""
    assert ("harness-new-tests", "check") in NEEDS_COMMITS
    assert not takes_input(call.program, call.args)


@then("the command starts and asks for the sign-in it needs")
def needs_sign_in(world: World) -> None:
    """The harness found and started the command."""
    assert (world.code, "GITHUB_TOKEN" in world.said) == (2, True), world.said


@then("the harness is asked once, with the container's commits")
def sent_once(world: World) -> None:
    """One request, naming the branch and the commit."""
    head = git(world.repo, "rev-parse", "HEAD")
    assert [(call.program, call.args) for call in world.asked] == [
        ("harness-new-tests", ("check", "7"))
    ]
    assert (world.asked[0].head, world.asked[0].branch) == (head, "main")


@then("nothing was sent to the harness")
def not_sent(world: World) -> None:
    """The door was never asked."""
    assert world.asked == []


@then(parsers.parse('the step fails and the PR says "{words}" with "{name}"'))
def step_fails(world: World, words: str, name: str) -> None:
    """The check after the step is as strict as before."""
    comments = [comment.body for comment in world.github.stored]
    assert world.ran == ["1"], comments
    assert any(words in body and name in body for body in comments), comments
