"""On GitHub every team step runs in the container, and no way to the plain call is left
(spec 066 AC1)."""

import ast
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from vidhi.adapters.claude_cli import ClaudeOutput
from vidhi.cli import step as stepcli
from vidhi.cli.claude_run import boxed_claude_run, claude_run_from_environment
from vidhi.core.context import PrContext
from vidhi.core.outcome import Outcome
from vidhi.core.project import load_project
from vidhi.core.run_record import read_run_records
from vidhi.services import plugin_check
from vidhi.services.box_step import BoxedStep
from vidhi.services.interview import run_interview
from vidhi.services.run_step import ClaudeRun, run_step
from vidhi.services.team_box import BoxError

from .conftest import write_settings
from .fakes import BOT
from .test_interview import APPROVERS, TEAM, FakeSteps, InterviewHub
from .test_pipeline import OWNER, Claude, Hub, said

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "src" / "vidhi"
LOADED = json.dumps({"type": "system", "subtype": "init", "plugins": [{"name": "vidhi"}]})


@pytest.fixture
def on_github(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The settings a workflow run has."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("VIDHI_DEFAULT_BRANCH", "trunk")
    monkeypatch.setenv("VIDHI_PLUGIN_DIR", str(tmp_path / "plugin"))
    monkeypatch.setattr("shutil.which", lambda name: f"/opt/bin/{name}")


@pytest.mark.AC1
@pytest.mark.usefixtures("on_github")
@pytest.mark.parametrize("build", [claude_run_from_environment, boxed_claude_run])
def test_a_run_on_github_starts_claude_in_the_container(build: object, tmp_path: Path) -> None:
    """The step and the plugin check both go through the one boxed call."""
    run = build(tmp_path)  # type: ignore[operator]
    assert isinstance(run.box, BoxedStep)
    assert run.claude.runner == run.box
    assert (run.box.checkout, run.box.default) == (tmp_path, "trunk")
    assert (run.box.claude, run.box.plugin) == (Path("/opt/bin/claude"), tmp_path / "plugin")
    assert run.place.ran_on == "github"


@pytest.mark.AC1
def test_a_run_on_the_owners_computer_has_no_container(tmp_path: Path) -> None:
    """Nothing changes there."""
    assert claude_run_from_environment(tmp_path).box is None


@pytest.mark.AC1
@pytest.mark.usefixtures("on_github")
@pytest.mark.parametrize(
    ("missing", "named"),
    [("VIDHI_DEFAULT_BRANCH", "VIDHI_DEFAULT_BRANCH"), ("VIDHI_PLUGIN_DIR", "plugin")],
)
def test_a_run_that_cannot_be_boxed_stops_and_never_runs_outside(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, missing: str, named: str
) -> None:
    """Building the run is fine, for events that start no Claude; starting it is not."""
    monkeypatch.delenv(missing)
    monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
    box = claude_run_from_environment(tmp_path).box
    assert isinstance(box, BoxedStep)
    for start in (box, box.check):
        with pytest.raises(BoxError, match=named):
            start(["claude"], {"HARNESS_ROLE": "engineer"})


@pytest.mark.AC1
@pytest.mark.usefixtures("on_github")
def test_a_run_with_no_claude_code_installed_says_so(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The workflow has to install it."""
    monkeypatch.setattr("shutil.which", lambda name: None)
    box = claude_run_from_environment(tmp_path).box
    assert isinstance(box, BoxedStep)
    with pytest.raises(BoxError, match="Claude Code"):
        box(["claude"], {"HARNESS_ROLE": "engineer"})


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


@pytest.mark.AC1
def test_no_new_place_can_start_claude_outside_the_container_unnoticed() -> None:
    """Runs are made in two places: one boxes them on GitHub, the other is for a terminal."""
    assert files_calling("ClaudeRun") == {"cli/claude_run.py", "cli/step.py"}
    assert files_calling("TimedClaude") == {"cli/claude_run.py"}
    assert "cli/review.py" in files_calling("boxed_claude_run")


@pytest.mark.AC1
@pytest.mark.usefixtures("on_github")
def test_a_step_by_hand_is_refused_on_github(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """That command starts Claude plainly, so a workflow may not use it."""
    monkeypatch.setattr("sys.argv", ["harness-step", "spec", "1"])
    with pytest.raises(SystemExit):
        stepcli.main()
    assert "computer" in capsys.readouterr().err


@pytest.mark.AC1
def test_every_workflow_step_that_starts_claude_names_the_default_branch() -> None:
    """The container's settings come from that branch."""
    starts = re.compile(
        r"harness-pipeline (run|interview|onboard|walkthrough)\s|harness-review run\s"
        r"|harness-architecture-review start\b"
    )
    found = 0
    for path in (ROOT / ".github" / "workflows").glob("*.yml"):
        # One piece of text per step: each starts with a dash at the steps' indent.
        for block in re.split(r"(?m)^ {6}- ", path.read_text(encoding="utf-8")):
            if starts.search(block):
                found += 1
                assert re.search(r"(?m)^ +VIDHI_DEFAULT_BRANCH:", block), f"{path.name}: {block}"
    assert found >= 6


@dataclass
class Box(Claude):
    """A stand-in for the container: what it is asked, and what it refused."""

    checked: list[list[str]] = field(default_factory=list[list[str]])
    refused: tuple[str, ...] = ()
    loads: bool = True
    fails: str = ""

    def check(self, command: list[str], env: dict[str, str]) -> str:
        """The plugin check inside the container."""
        self.checked.append(command)
        if not self.loads:
            raise BoxError("No container here.")
        return LOADED

    returned: list[Path] = field(default_factory=list[Path])
    said: ClaudeOutput | None = None

    def returns(self, file: Path) -> None:
        """Remember what the harness waits for."""
        assert not self.calls, "asked for after Claude had already run"
        self.returned.append(file)

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Run Claude, or fail the way the container does."""
        if self.fails:
            raise BoxError(self.fails, self.said)
        return super().__call__(command, env)


def bug_run(tmp_path: Path, box: Box) -> tuple[Hub, Outcome]:
    """One bug-repro step run with the stand-in container."""
    write_settings(tmp_path)
    hub = Hub()
    hub.add_issue(1, "bug")
    context = PrContext(load_project(tmp_path), hub, frozenset({OWNER}), frozenset({OWNER, BOT}))
    return hub, run_step("bug-repro", 1, context, ClaudeRun(box, box=box))


@pytest.fixture
def no_outside_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """The plain plugin check must not be used."""

    def outside(command: list[str], env: dict[str, str]) -> str:
        raise AssertionError("Claude was started outside the container")

    monkeypatch.setattr(plugin_check, "PREFLIGHT", outside)


@pytest.mark.AC1
@pytest.mark.usefixtures("no_outside_check")
def test_the_plugin_check_runs_in_the_container(tmp_path: Path) -> None:
    """It starts Claude Code in the project's folder, so it may not run outside."""
    box = Box()
    bug_run(tmp_path, box)
    assert len(box.checked) == 1
    assert len(box.calls) == 1


@pytest.mark.AC1
@pytest.mark.usefixtures("no_outside_check")
def test_a_container_that_cannot_start_stops_the_step_with_its_reason(tmp_path: Path) -> None:
    """Claude is not started."""
    box = Box(loads=False)
    _, outcome = bug_run(tmp_path, box)
    assert outcome.code == 1
    assert "No container here." in "\n".join(line.text for line in outcome.lines)
    assert not box.calls


@pytest.mark.AC1
@pytest.mark.usefixtures("no_outside_check")
def test_a_container_that_fails_during_the_step_says_why_and_leaves_a_record(
    tmp_path: Path,
) -> None:
    """A run that was started is counted."""
    box = Box(fails="The container could no longer be used, so the step stopped.")
    hub, outcome = bug_run(tmp_path, box)
    assert outcome.code == 1
    assert "could no longer be used" in "\n".join(line.text for line in outcome.lines)
    records = read_run_records(hub.comments(1), project="p", trusted=frozenset({BOT, OWNER}))
    assert [record.fields["outcome"] for record in records] == ["error"]


@pytest.mark.AC1
@pytest.mark.usefixtures("no_outside_check")
def test_a_failure_after_claude_ran_keeps_what_it_used_and_said(tmp_path: Path) -> None:
    """The owner pays for that run, so it is in the record; it is still not done."""
    result = {
        "type": "result",
        "subtype": "success",
        "result": "I wrote it.",
        "num_turns": 7,
        "total_cost_usd": 1.5,
    }
    box = Box(fails="The team's commits could not be taken.", said=ClaudeOutput(json.dumps(result)))
    hub, outcome = bug_run(tmp_path, box)
    assert outcome.code == 1
    assert "could not be taken" in "\n".join(line.text for line in outcome.lines)
    assert outcome.last_message.endswith("I wrote it.")
    records = read_run_records(hub.comments(1), project="p", trusted=frozenset({BOT, OWNER}))
    assert [(r.fields["outcome"], r.fields["turns"]) for r in records] == [("error", "7")]


@pytest.mark.AC1
def test_the_interview_asks_for_its_draft_back(example_repo: Path) -> None:
    """The team writes it in the container, and the harness reads it outside."""
    hub = InterviewHub()
    box = Box()
    steps = FakeSteps()
    context = PrContext(load_project(example_repo), hub, APPROVERS, TEAM | APPROVERS)
    run = ClaudeRun(box, box=box)
    run_interview(context, 7, comment_id=None, run=run, step_runner=steps)
    arguments = steps.runs[0][2]
    assert box.returned == [Path(arguments[arguments.index("--draft") + 1])]


@pytest.mark.AC6
@pytest.mark.usefixtures("no_outside_check")
def test_refused_websites_are_in_the_steps_run_record(tmp_path: Path) -> None:
    """The owner sees what to add to the list."""
    box = Box(refused=("Refused website: example.com.",))
    hub, _ = bug_run(tmp_path, box)
    assert "Refused website: example.com." in said(hub, 1)
