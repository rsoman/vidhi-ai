"""On GitHub every place that starts Claude sends the team's commands into the container, and no
way to the plain call is left."""

import ast
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from vidhi.adapters.claude_cli import ClaudeOutput, claude_command
from vidhi.cli import claude_run
from vidhi.cli import step as stepcli
from vidhi.core.box_commands import BoxCall
from vidhi.core.context import PrContext
from vidhi.core.outcome import Outcome
from vidhi.core.project import load_project
from vidhi.core.run_record import read_run_records
from vidhi.core.step_result import earlier_branch
from vidhi.services import plugin_check
from vidhi.services.box_commands import HostCommands
from vidhi.services.box_step import BoxedStep
from vidhi.services.interview import run_interview
from vidhi.services.run_step import ClaudeRun, RunPlace, run_step
from vidhi.services.team_box import BoxError

from .conftest import write_settings
from .fakes import BOT
from .test_box_step import (
    GITHUB,
    GITHUB_NAMES,
    committed,
    given,
    needs_docker,
    pinned,
    program,
    project,
    ready,
    settings,
    step,
)
from .test_interview import APPROVERS, TEAM, FakeSteps, InterviewHub, _labeled
from .test_pipeline import OWNER, Claude, Hub, said
from .test_team_clone import commit, git

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "src" / "vidhi"
WORKFLOWS = ROOT / ".github" / "workflows"
LOADED = json.dumps({"type": "system", "subtype": "init", "plugins": [{"name": "vidhi"}]})
NO_DOCKER = (
    "The team's commands cannot be run in a container, so the step did not start. Run it where "
    "Docker works."
)
CLAUDE_VERSION = "2.1.358"
linux = pytest.mark.skipif(sys.platform == "win32", reason="the container runs on Linux")


@pytest.fixture
def on_github(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The settings a workflow run has."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("VIDHI_DEFAULT_BRANCH", "trunk")
    monkeypatch.setenv("VIDHI_PLUGIN_DIR", str(tmp_path / "plugin"))


@pytest.mark.usefixtures("on_github")
@pytest.mark.parametrize("build", ["claude_run_from_environment", "boxed_claude_run"])
def test_a_run_on_github_starts_claude_through_the_boxed_step(build: str, tmp_path: Path) -> None:
    """The step and the plugin check both go through the one boxed call."""
    run = getattr(claude_run, build)(tmp_path)
    assert isinstance(run.box, BoxedStep)
    assert run.claude.runner == run.box
    assert (run.box.checkout, run.box.default) == (tmp_path, "trunk")
    assert run.box.plugin == tmp_path / "plugin"
    assert run.place.ran_on == "github"


def test_a_run_on_the_owners_computer_has_no_container(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nothing changes there."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert claude_run.claude_run_from_environment(tmp_path).box is None


@pytest.mark.usefixtures("on_github")
@pytest.mark.parametrize(
    ("missing", "named"),
    [("VIDHI_DEFAULT_BRANCH", "VIDHI_DEFAULT_BRANCH"), ("VIDHI_PLUGIN_DIR", "plugin")],
)
def test_a_run_missing_a_setting_stops_only_when_claude_is_started(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, missing: str, named: str
) -> None:
    """Some events start no Claude, so building the run is fine."""
    monkeypatch.delenv(missing)
    box = claude_run.claude_run_from_environment(tmp_path).box
    assert isinstance(box, BoxedStep)
    for start in (box, box.check):
        with pytest.raises(BoxError, match=named):
            start(["claude"], {"HARNESS_ROLE": "engineer"})


def noted(tmp_path: Path) -> Path:
    """A stand-in for Claude Code that writes down how it was started."""
    note = tmp_path / "started.json"
    program(
        tmp_path,
        sys.executable,
        "import json, os, sys\n"
        f"open({str(note)!r}, 'w').write(json.dumps("
        "{'args': sys.argv[1:], 'cwd': os.getcwd(), 'env': dict(os.environ),"
        " 'git': __import__('subprocess').call(['git', 'rev-parse']),"
        " 'plugin': [os.path.isfile(a + '/.claude-plugin/plugin.json')"
        " for b, a in zip(sys.argv, sys.argv[1:]) if b == '--plugin-dir']}))\n"
        f"print({LOADED!r})\n",
    )
    return note


def without_docker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Put a docker that always fails first on the harness's own path."""
    shim = tmp_path / "shim" / "docker"
    shim.parent.mkdir()
    shim.write_text("#!/bin/sh\nexit 1\n")
    shim.chmod(0o755)
    monkeypatch.setenv("PATH", f"{shim.parent}{os.pathsep}{os.environ['PATH']}")


@linux
@pytest.mark.parametrize("way", ["check", "run"])
def test_without_docker_the_step_says_so_and_claude_never_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, way: str
) -> None:
    """Nothing runs outside a container instead."""
    checkout = project(tmp_path, settings(f"x@sha256:{'0' * 64}"))
    note = noted(tmp_path)
    without_docker(tmp_path, monkeypatch)
    boxed = step(checkout)
    env = given(tmp_path)
    env["PATH"] = f"{tmp_path / 'program'}{os.pathsep}{os.environ['PATH']}"
    start = boxed.check if way == "check" else boxed
    with pytest.raises(BoxError) as stopped:
        start(["claude"], env)
    assert str(stopped.value).startswith(NO_DOCKER)
    assert not note.exists()


@linux
def test_the_plugin_check_of_a_project_with_no_image_is_refused(tmp_path: Path) -> None:
    """The step stops at its first use of the box."""
    note = noted(tmp_path)
    with pytest.raises(BoxError, match="default image"):
        step(project(tmp_path, settings())).check(["claude"], given(tmp_path))
    assert not note.exists()


@needs_docker
def test_the_plugin_check_takes_nothing_from_the_project_and_holds_no_github_token(
    tmp_path: Path,
) -> None:
    """A pull request's own Claude settings and hooks must not act during the check."""
    checkout = project(tmp_path, settings(pinned()))
    note = noted(tmp_path)
    command = claude_command("/usage", model="sonnet", plugin_dir=ROOT)
    env = given(tmp_path, CLAUDE_CONFIG_DIR=str(tmp_path / "owners-claude"))
    printed = step(checkout).check(command, env)
    assert "vidhi" in printed
    started = json.loads(note.read_text())
    args = started["args"]
    assert args[args.index("--setting-sources") + 1] == ""
    assert not Path(started["cwd"]).is_relative_to(checkout.resolve())
    assert not set(GITHUB_NAMES) & set(started["env"])
    assert not [value for value in started["env"].values() if GITHUB in value]
    assert "CLAUDE_CONFIG_DIR" not in started["env"]
    assert (started["env"]["UV_NO_CONFIG"], started["env"]["UV_NO_PROJECT"]) == ("1", "1")
    assert started["git"] != 0
    assert "GIT_DIR" in started["env"]
    assert not Path(started["env"]["HOME"]).is_relative_to(checkout.resolve())
    assert "--strict-mcp-config" in args
    assert args[args.index("--plugin-dir") + 1] != str(ROOT)
    assert started["plugin"] == [True]


@linux
def test_a_git_failure_comes_out_as_the_boxed_steps_own_error(tmp_path: Path) -> None:
    """The flows that start Claude handle one kind of error."""
    checkout = project(tmp_path, settings())
    boxed = BoxedStep(checkout, plugin=ROOT, default="no-such-branch")
    with pytest.raises(BoxError, match="no-such-branch"):
        boxed(["claude"], given(tmp_path))


def kept_files(checkout: Path) -> Path:
    """Lay uncommitted files over the checkout, as the harness does with the default branch's
    settings for a pull request."""
    laid = checkout / ".harness" / "project.toml"
    laid.write_text("laid by the harness")
    return laid


@needs_docker
@pytest.mark.parametrize("where", ["a branch", "no branch", "the default branch"])
def test_a_step_that_commits_nothing_leaves_the_checkout_as_it_was(
    tmp_path: Path, where: str
) -> None:
    """A review or walkthrough must not undo the settings the harness laid over the checkout."""
    checkout, boxed = ready(tmp_path, "true\n")
    if where == "no branch":
        git(checkout, "checkout", "-q", "--detach")
    if where == "the default branch":
        git(checkout, "checkout", "-q", "-B", "main", "origin/main")
    head = git(checkout, "rev-parse", "HEAD")
    laid = kept_files(checkout)
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert laid.read_text() == "laid by the harness"
    assert git(checkout, "rev-parse", "HEAD") == head


@needs_docker
def test_a_shallow_checkout_as_the_interview_job_makes_it_still_takes_commits(
    tmp_path: Path,
) -> None:
    """The interview and onboarding jobs fetch only the last commit."""
    full = project(tmp_path, settings(pinned()))
    seed = tmp_path / "seed"
    git(seed, "checkout", "-q", "main")
    commit(seed, "second.txt", "two")
    git(seed, "push", "-q", str(tmp_path / "server.git"), "main")
    shallow = tmp_path / "shallow"
    address = f"file://{tmp_path / 'server.git'}"
    git(full, "clone", "-q", "--depth", "1", "-b", "main", address, str(shallow))
    program(tmp_path, "/bin/sh", f'"$CLAUDE_CODE_SHELL_PREFIX" "{committed("a")}"\n')
    git(shallow, "checkout", "-q", "-b", "step")
    step(shallow)(["claude"], given(tmp_path), timeout_s=300)
    assert git(shallow, "show", "HEAD:a") == "x"


@needs_docker
def test_the_file_the_harness_waits_for_is_the_one_the_guard_lets_be_written(
    tmp_path: Path,
) -> None:
    """The interview's draft lies outside the step's folders."""
    checkout = project(tmp_path, settings(pinned()))
    seen = tmp_path / "box.json"
    program(tmp_path, "/bin/sh", f'cp "$VIDHI_BOX/box.json" {seen}\n')
    boxed = step(checkout)
    boxed.returns(tmp_path / "draft.json")
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert json.loads(seen.read_text())["returned"] == [str(tmp_path / "draft.json")]
    boxed(["claude"], given(tmp_path), timeout_s=300)
    assert json.loads(seen.read_text())["returned"] == []


def test_the_server_is_asked_with_the_steps_own_git_settings(tmp_path: Path) -> None:
    """A private project's server answers only with the step's token, which reaches git there."""
    checkout = project(tmp_path, settings())
    server = tmp_path / "server.git"
    git(checkout, "remote", "set-url", "origin", "vidhi-test:server")
    env = dict(os.environ) | {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": f"url.{server}.insteadOf",
        "GIT_CONFIG_VALUE_0": "vidhi-test:server",
    }
    host = HostCommands(checkout, "engineer", git(checkout, "rev-parse", "origin/main"), env)
    answer = host(BoxCall("harness-github", ("push",), "", "step", "", b""))
    assert "exists already" in answer.out + answer.err


@dataclass
class Box(Claude):
    """A stand-in for the boxed step: what it is asked, and what it refused."""

    checked: list[list[str]] = field(default_factory=list[list[str]])
    refused: tuple[str, ...] = ()
    loads: bool = True
    fails: str = ""
    returned: list[Path] = field(default_factory=list[Path])
    said: ClaudeOutput | None = None
    continued: list[str] = field(default_factory=list[str])

    def continues(self, branch: str) -> None:
        """Remember the branch an earlier run left."""
        self.continued.append(branch)

    def check(self, command: list[str], env: dict[str, str]) -> str:
        """The plugin check."""
        self.checked.append(command)
        if not self.loads:
            raise BoxError("No container here.")
        return LOADED

    def returns(self, file: Path) -> None:
        """Remember what the harness waits for."""
        assert not self.calls, "asked for after Claude had already run"
        self.returned.append(file)

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Run Claude, or fail the way the boxed step does."""
        if self.fails:
            raise BoxError(self.fails, self.said)
        return super().__call__(command, env)


def bug_run(tmp_path: Path, box: Box, *notes: tuple[str, str]) -> tuple[Hub, Outcome]:
    """One spec step run with the stand-in. notes are comments already on the issue, each as its
    author and text."""
    write_settings(tmp_path)
    hub = Hub()
    hub.add_issue(1, "ready")
    for author, text in notes:
        hub.create_comment(1, text, author=author)
    context = PrContext(load_project(tmp_path), hub, frozenset({OWNER}), frozenset({OWNER, BOT}))
    return hub, run_step(
        "spec", 1, context, ClaudeRun(box, box=box, place=RunPlace(ran_on="github"))
    )


def records(hub: Hub) -> list[tuple[str, str]]:
    """The outcome and turns of each run record on the issue."""
    found = read_run_records(hub.comments(1), project="example", trusted=frozenset({BOT, OWNER}))
    return [(str(record.fields["outcome"]), str(record.fields["turns"])) for record in found]


@pytest.fixture
def no_outside_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """The plain plugin check must not be used."""

    def outside(command: list[str], env: dict[str, str]) -> str:
        raise AssertionError("Claude was started by the plain call")

    monkeypatch.setattr(plugin_check, "PREFLIGHT", outside)


@pytest.mark.usefixtures("no_outside_check")
def test_the_plugin_check_goes_through_the_box(tmp_path: Path) -> None:
    """Checked once, then run once."""
    box = Box()
    bug_run(tmp_path, box)
    assert (len(box.checked), len(box.calls)) == (1, 1)


@pytest.mark.usefixtures("no_outside_check")
def test_a_box_that_cannot_be_used_stops_the_step_with_its_reason(tmp_path: Path) -> None:
    """Claude is not started, and the record does not blame the plugin."""
    box = Box(loads=False)
    hub, outcome = bug_run(tmp_path, box)
    assert outcome.code == 1
    assert "No container here." in "\n".join(line.text for line in outcome.lines)
    assert not box.calls
    assert "plugin did not load" not in said(hub, 1)


@pytest.mark.usefixtures("no_outside_check")
def test_a_box_that_fails_during_the_step_says_why_and_leaves_a_record(tmp_path: Path) -> None:
    """A run that was started is counted."""
    box = Box(fails="The container could no longer be used, so the step stopped.")
    hub, outcome = bug_run(tmp_path, box)
    assert outcome.code == 1
    assert "could no longer be used" in "\n".join(line.text for line in outcome.lines)
    assert [ended for ended, _ in records(hub)] == ["error"]


@pytest.mark.usefixtures("no_outside_check")
def test_a_failure_after_claude_ran_keeps_what_it_used_and_said(tmp_path: Path) -> None:
    """The owner pays for that run, so it is in the record; it is still not done."""
    result = {"type": "result", "subtype": "success", "result": "I wrote it.", "num_turns": 7}
    box = Box(fails="The team's commits could not be taken.", said=ClaudeOutput(json.dumps(result)))
    hub, outcome = bug_run(tmp_path, box)
    assert outcome.code == 1
    assert "could not be taken" in "\n".join(line.text for line in outcome.lines)
    assert outcome.last_message.endswith("I wrote it.")
    assert records(hub) == [("error", "7")]


@pytest.mark.usefixtures("no_outside_check")
def test_what_was_refused_is_named_in_the_steps_run_record(tmp_path: Path) -> None:
    """The owner sees what to add to the list."""
    refused = ("Refused website: example.com.", "Refused file: /etc/passwd.")
    hub, _ = bug_run(tmp_path, Box(refused=refused))
    for reason in refused:
        assert reason in said(hub, 1)


def left(branch: str) -> str:
    """What the harness writes when a run pushed its work and did not finish."""
    return f"The step left no pull request. Its work is on the branch `{branch}`."


@pytest.mark.usefixtures("no_outside_check")
@pytest.mark.parametrize(
    ("notes", "branch"),
    [
        ((), ""),
        (((BOT, left("spec-001-a")), (BOT, left("spec-001-b"))), "spec-001-b"),
        ((("someone", left("main-fix")),), ""),
        (((BOT, left("--upload-pack=x")),), ""),
    ],
)
def test_a_retry_is_told_the_branch_only_the_harness_named(
    tmp_path: Path, notes: tuple[tuple[str, str], ...], branch: str
) -> None:
    """The latest note of a trusted account counts, and only an ordinary branch name."""
    box = Box()
    bug_run(tmp_path, box, *notes)
    assert box.continued == [branch]


@pytest.mark.parametrize(
    ("step", "named", "expected"),
    [
        ("spec", "spec-007-a-thing", "spec-007-a-thing"),
        ("spec", "someones-feature", ""),
        ("spec", "bug-9", ""),
        ("bug-repro", "bug-9", "bug-9"),
        ("bug-repro", "bug-8", "bug-9"),
        ("bug-repro", "spec-007-a-thing", "bug-9"),
    ],
)
def test_a_retry_may_only_go_on_from_a_branch_its_step_makes(
    step: str, named: str, expected: str
) -> None:
    """The team can write such a note itself, so the name has to be one of the step's own."""
    assert earlier_branch([left(named)], step, 9) == expected


def test_a_later_note_with_a_strange_name_does_not_hide_the_real_one() -> None:
    """The team's quoted last words come after the harness's note."""
    notes = [left("spec-007-a") + " " + left("someones-feature")]
    assert earlier_branch(notes, "spec", 9) == "spec-007-a"


def test_the_interview_asks_for_its_draft_to_be_writable(example_repo: Path) -> None:
    """The team writes it with a file tool, outside the step's folders."""
    hub, box, steps = InterviewHub(events=_labeled()), Box(), FakeSteps()
    context = PrContext(load_project(example_repo), hub, APPROVERS, TEAM | APPROVERS)
    run_interview(context, 7, comment_id=None, run=ClaudeRun(box, box=box), step_runner=steps)
    arguments = steps.runs[0][2]
    assert box.returned == [Path(arguments[arguments.index("--draft") + 1])]


def called(path: Path) -> set[str]:
    """The names of everything a source file calls."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    functions = (node.func for node in ast.walk(tree) if isinstance(node, ast.Call))
    return {getattr(f, "id", getattr(f, "attr", "")) for f in functions}


def files_calling(name: str) -> set[str]:
    """The source files that call something of that name."""
    return {
        str(path.relative_to(SOURCE)).replace("\\", "/")
        for path in SOURCE.rglob("*.py")
        if name in called(path)
    }


def test_no_new_place_can_start_claude_outside_the_box_unnoticed() -> None:
    """Runs are made in two places: one boxes them on GitHub, the other is for a terminal."""
    assert files_calling("ClaudeRun") == {"cli/claude_run.py", "cli/step.py"}
    assert files_calling("TimedClaude") == {"cli/claude_run.py"}
    assert "cli/review.py" in files_calling("boxed_claude_run")


@pytest.mark.usefixtures("on_github")
def test_a_step_by_hand_is_refused_on_github(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """That command starts Claude plainly, so a workflow may not use it."""
    monkeypatch.setattr("sys.argv", ["harness-step", "spec", "1"])
    with pytest.raises(SystemExit):
        stepcli.main()
    assert "your own computer" in capsys.readouterr().err


def files_importing(name: str) -> set[str]:
    """The source files that import that name from the module that starts Claude."""
    found: set[str] = set()
    for path in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module == "vidhi.adapters.claude_cli":
                if name in {alias.name for alias in node.names}:
                    found.add(path.relative_to(SOURCE).as_posix())
            elif isinstance(node, ast.ImportFrom) and node.module == "vidhi.adapters":
                assert "claude_cli" not in {alias.name for alias in node.names}, path
            elif isinstance(node, ast.Import):
                assert "vidhi.adapters.claude_cli" not in {a.name for a in node.names}, path
    return found


@pytest.mark.parametrize(
    ("name", "files"),
    [
        ("run_claude_process", {"services/box_claude.py", "services/review.py"}),
        ("run_claude", {"cli/step.py", "services/plugin_check.py"}),
        ("claude_command", {"services/run_step.py", "services/plugin_check.py"}),
    ],
)
def test_only_these_files_can_start_claude(name: str, files: set[str]) -> None:
    """A new way of starting Claude has to be looked at here."""
    assert files_importing(name) == files


def test_no_workflow_starts_claude_by_hand() -> None:
    """Only the harness's own commands do, which box it."""
    for path in WORKFLOWS.glob("*.yml"):
        lines = path.read_text(encoding="utf-8").splitlines()
        code = "\n".join(line for line in lines if not line.lstrip().startswith("#"))
        assert not re.search(r"harness-step|\bclaude +(-p|--print)\b", code), path.name


@pytest.mark.usefixtures("on_github")
@pytest.mark.parametrize("name", ["issue", "onboard"])
def test_an_interview_by_hand_is_refused_on_github_before_claude_starts(
    name: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """No one can answer there."""

    def started(*args: object) -> str:
        raise AssertionError("Claude was started")

    write_settings(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(stepcli, "run_claude_interactive", started)
    monkeypatch.setattr(plugin_check, "PREFLIGHT", started)
    monkeypatch.setattr("sys.argv", ["harness-step", name, "a line"])
    with pytest.raises(SystemExit) as ended:
        stepcli.main()
    assert ended.value.code == 2
    assert "GitHub workflow" in capsys.readouterr().err


STARTS = re.compile(
    r"harness-pipeline (run|interview|onboard|walkthrough)\s|harness-review run\s"
    r"|harness-architecture-review start\b"
)


def test_every_workflow_step_that_starts_claude_names_the_default_branch_and_plugin() -> None:
    """The box's settings come from that branch, and its plugin from that folder."""
    found = 0
    for path in WORKFLOWS.glob("*.yml"):
        # One piece of text per step: each starts with a dash at the steps' indent.
        for block in re.split(r"(?m)^ {6}- ", path.read_text(encoding="utf-8")):
            if STARTS.search(block):
                found += 1
                for name in ("VIDHI_DEFAULT_BRANCH", "VIDHI_PLUGIN_DIR"):
                    assert re.search(rf"(?m)^ +{name}:", block), f"{path.name}: {name}: {block}"
    assert found >= 6


def test_every_workflow_installs_the_one_named_claude_code() -> None:
    """The wrapper and the guard were tried on this version only."""
    installs = [
        line.strip()
        for path in WORKFLOWS.glob("*.yml")
        for line in path.read_text(encoding="utf-8").splitlines()
        if "@anthropic-ai/claude-code" in line
    ]
    assert len(installs) >= 6
    for line in installs:
        assert line.endswith(f"@anthropic-ai/claude-code@{CLAUDE_VERSION}"), line


def test_this_repository_lists_the_sites_its_own_install_needs() -> None:
    """Its install runs inside the container, which reaches only listed sites."""
    sites = load_project(ROOT).allowed_sites
    assert {"pypi.org", "files.pythonhosted.org"} <= set(sites)
