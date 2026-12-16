"""Choosing the model per step (spec 008 AC1 to AC8, plan 008).

Each test writes the example project settings with an optional [models] table into a temp git
repository and runs the step with a stand-in Claude that records the command line and environment
it was given. GitHub is the in-memory FakeGitHub, so no network is needed.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import EXAMPLE_SETTINGS, write_settings
from tests.fakes import BOT, FakeGitHub
from vidhi.core.context import PrContext
from vidhi.core.github import Comment
from vidhi.core.guard import decide
from vidhi.core.outcome import Outcome
from vidhi.core.pr_record import PrRecord
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.core.run_record import read_run_records
from vidhi.core.steps import STEP_ROLES
from vidhi.services.doctor import check_project
from vidhi.services.export import pr_export
from vidhi.services.run_step import ClaudeRun, RunPlace, run_step

TRUSTED = frozenset({BOT, "the-owner"})
REPO_ROOT = Path(__file__).resolve().parents[1]
OK_RESULT: dict[str, Any] = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "num_turns": 2,
    "modelUsage": {"claude-opus-5-5": {"inputTokens": 10, "outputTokens": 5}},
}
# What Claude Code ends with when the first request fails on the model (model configuration page).
REFUSED_RESULT: dict[str, Any] = {
    "type": "result",
    "subtype": "success",
    "is_error": True,
    "num_turns": 1,
    "modelUsage": {},
    "result": "There's an issue with the selected model (opux). It may not exist or you may not "
    "have access to it. Run --model to pick a different model.",
}


class RecordingClaude:
    """Stands in for Claude: remembers each command line and environment, answers with result."""

    def __init__(self, result: dict[str, Any] | None = None) -> None:
        """Answer every run with result (a successful one by default)."""
        self.result = result or OK_RESULT
        self.commands: list[list[str]] = []
        self.envs: list[dict[str, str]] = []

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Record the call and return the result message as Claude's output."""
        self.commands.append(command)
        self.envs.append(env)
        return json.dumps(self.result)


def _project(root: Path, models: str | None = None) -> Project:
    """The example project, with a [models] table holding the given lines when models is given."""
    write_settings(root, "" if models is None else f"\n[models]\n{models}\n")
    return load_project(root)


def _run(
    project: Project,
    step: str = "review",
    claude: RecordingClaude | None = None,
    place: RunPlace | None = None,
) -> tuple[RecordingClaude, FakeGitHub, Outcome]:
    """Run one step on PR 7 with the stand-in Claude; the Claude, the PR and the outcome."""
    claude = claude or RecordingClaude()
    github = FakeGitHub()
    run = ClaudeRun(claude, place=place) if place else ClaudeRun(claude)
    outcome = run_step(step, 7, PrContext(project, github, frozenset(), TRUSTED), run)
    return claude, github, outcome


def _model_arg(command: list[str]) -> str:
    """The value after --model on a Claude command line."""
    return command[command.index("--model") + 1]


def _record_fields(github: FakeGitHub) -> dict[str, int | float | str]:
    """The fields of the one run record posted on the PR."""
    (record,) = read_run_records(github.comments(7), project="example", trusted=TRUSTED)
    return record.fields


# AC1: a named step always runs on its model, on the owner's computer and on GitHub.


@pytest.mark.spec008_AC1
def test_a_named_step_runs_on_its_own_model(tmp_path: Path) -> None:
    claude, _, _ = _run(_project(tmp_path, 'review = "opus"'))
    assert _model_arg(claude.commands[0]) == "opus"


@pytest.mark.spec008_AC1
def test_a_named_step_runs_on_its_model_on_github(tmp_path: Path) -> None:
    place = RunPlace(ran_on="github", run_url="https://github.com/acme/example/actions/runs/1")
    claude, _, _ = _run(_project(tmp_path, 'review = "opus"'), place=place)
    assert _model_arg(claude.commands[0]) == "opus"


# AC2: a step not named runs on the project's model; no [models] runs as before.


@pytest.mark.spec008_AC2
def test_a_step_not_named_runs_on_the_projects_model(tmp_path: Path) -> None:
    claude, _, _ = _run(_project(tmp_path, 'review = "opus"'), step="implement")
    assert _model_arg(claude.commands[0]) == "sonnet"


@pytest.mark.spec008_AC2
def test_a_project_without_models_runs_exactly_as_before(tmp_path: Path) -> None:
    """C1: the same command line as with an empty [models] table, on the project's model."""
    claude_without, _, _ = _run(_project(tmp_path))
    claude_empty, _, _ = _run(_project(tmp_path, ""))
    assert claude_without.commands == claude_empty.commands
    assert _model_arg(claude_without.commands[0]) == "sonnet"


# AC3: an unknown step or an empty model is an invalid setting.


@pytest.mark.spec008_AC3
def test_an_unknown_step_is_an_invalid_setting_listing_the_valid_steps(tmp_path: Path) -> None:
    with pytest.raises(ProjectConfigError) as error:
        _project(tmp_path, 'reveiw = "opus"')
    message = str(error.value)
    assert "[models] reveiw" in message
    assert ", ".join(sorted(STEP_ROLES)) in message


@pytest.mark.spec008_AC3
@pytest.mark.parametrize("value", ['""', "3", "[]"])
def test_an_empty_model_is_an_invalid_setting(tmp_path: Path, value: str) -> None:
    with pytest.raises(ProjectConfigError) as error:
        _project(tmp_path, f"review = {value}")
    message = str(error.value)
    assert "[models] review" in message
    assert ", ".join(sorted(STEP_ROLES)) in message


@pytest.mark.spec008_AC3
def test_models_that_is_not_a_table_is_an_invalid_setting(tmp_path: Path) -> None:
    # A top-level key must come before the first table, so it goes in front of the settings.
    (tmp_path / ".harness").mkdir()
    (tmp_path / ".harness" / "project.toml").write_text(
        'models = "opus"\n' + EXAMPLE_SETTINGS, encoding="utf-8"
    )
    with pytest.raises(ProjectConfigError, match=r"\[models\]"):
        load_project(tmp_path)


@pytest.mark.spec008_AC3
def test_the_health_check_reports_the_invalid_setting(tmp_path: Path) -> None:
    write_settings(tmp_path, '\n[models]\nreveiw = "opus"\n')
    problems = check_project(tmp_path, generic_dir=None, running_version="0.1.0")
    assert len(problems) == 1
    assert "[models] reveiw" in problems[0]


@pytest.mark.spec008_AC3
def test_harness_step_runs_nothing_with_an_invalid_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from vidhi.cli import step

    write_settings(tmp_path, '\n[models]\nreview = ""\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    called: list[list[str]] = []
    monkeypatch.setattr(step, "run_claude", lambda command, env: called.append(command) or "")
    monkeypatch.setattr("sys.argv", ["harness-step", "review", "7"])
    with pytest.raises(SystemExit) as stop:
        step.main()
    assert stop.value.code != 0
    assert called == []
    assert "[models] review" in capsys.readouterr().err


# AC4: a model Claude refuses fails the step, naming step, model and setting.


@pytest.mark.spec008_AC4
def test_a_refused_step_model_fails_naming_step_model_and_setting(tmp_path: Path) -> None:
    project = _project(tmp_path, 'review = "opux"')
    _, github, outcome = _run(project, claude=RecordingClaude(REFUSED_RESULT))
    assert outcome.code == 1
    assert "Step 'review' did not start" in outcome.stderr
    assert "'opux'" in outcome.stderr
    assert "[models] review in .harness/project.toml" in outcome.stderr
    assert _record_fields(github)["outcome"] == "error"


@pytest.mark.spec008_AC4
def test_a_refused_project_model_names_the_project_setting(tmp_path: Path) -> None:
    _, _, outcome = _run(_project(tmp_path), claude=RecordingClaude(REFUSED_RESULT))
    assert outcome.code == 1
    assert "'sonnet'" in outcome.stderr
    assert "[project] model in .harness/project.toml" in outcome.stderr


@pytest.mark.spec008_AC4
def test_an_error_that_is_not_about_the_model_gives_no_model_message(tmp_path: Path) -> None:
    """C2: a sign-in error still fails the step, without blaming the model."""
    signed_out = dict(REFUSED_RESULT, result="Authentication error: not signed in")
    _, _, outcome = _run(_project(tmp_path), claude=RecordingClaude(signed_out))
    assert outcome.code == 1
    assert "did not start" not in outcome.stderr


@pytest.mark.spec008_AC4
def test_an_api_not_found_error_naming_the_model_counts_as_refused(tmp_path: Path) -> None:
    api = dict(
        REFUSED_RESULT,
        result='API Error: 404 {"type":"error","error":{"type":"not_found_error",'
        '"message":"model: opux"}}',
    )
    _, _, outcome = _run(_project(tmp_path, 'review = "opux"'), claude=RecordingClaude(api))
    assert "did not start" in outcome.stderr


# AC5: the run record names the model and where it came from.


@pytest.mark.spec008_AC5
def test_the_run_record_names_the_steps_model_and_its_setting(tmp_path: Path) -> None:
    _, github, _ = _run(_project(tmp_path, 'review = "opus"'))
    fields = _record_fields(github)
    assert fields["model"] == "opus"
    assert fields["model_from"] == "step"


@pytest.mark.spec008_AC5
def test_the_run_record_says_when_the_model_came_from_the_project(tmp_path: Path) -> None:
    _, github, _ = _run(_project(tmp_path, 'review = "opus"'), step="implement")
    fields = _record_fields(github)
    assert fields["model"] == "sonnet"
    assert fields["model_from"] == "project"


@pytest.mark.spec008_AC5
def test_the_export_carries_the_model_decoded(tmp_path: Path) -> None:
    _, github, _ = _run(_project(tmp_path, 'review = "claude-opus-5-5[1m]"'))
    pr = PrRecord(
        number=7,
        title="Demo",
        state="open",
        labels=(),
        created_at="",
        merged_at=None,
        additions=0,
        deletions=0,
        comments=tuple(github.comments(7)),
        commit_dates=(),
        first_commit_checks=(),
        spec_text=None,
    )
    lines, _ = pr_export(
        pr, project="example", approvers=frozenset(), trusted=TRUSTED, outcome=Outcome()
    )
    fields: Any = lines[0]["fields"]
    assert fields["model"] == "claude-opus-5-5[1m]"
    assert fields["model_from"] == "step"


@pytest.mark.spec008_AC5
def test_a_record_from_before_the_change_still_reads(tmp_path: Path) -> None:
    old = (
        "Run record: `review` round 1 by lead-engineer, ok.\n"
        "<!-- harness-run v1 project=example role=lead-engineer step=review round=1 "
        "outcome=ok models=claude-sonnet-5-5 -->"
    )
    (record,) = read_run_records(
        [Comment(id=1, body=old, author=BOT)], project="example", trusted=TRUSTED
    )
    assert "model" not in record.fields


# AC6: every part of a step runs on the step's model, subagents included.


@pytest.mark.spec008_AC6
def test_every_subagent_of_a_step_is_forced_onto_the_steps_model(tmp_path: Path) -> None:
    claude, _, _ = _run(_project(tmp_path, 'bug = "opus"'), step="bug")
    env = claude.envs[0]
    assert env["CLAUDE_CODE_SUBAGENT_MODEL"] == "opus"
    assert env["CLAUDE_CODE_SUBAGENT_MODEL_FORCE"] == "1"


@pytest.mark.spec008_AC6
def test_no_plugin_agent_names_a_model_of_its_own() -> None:
    for path in sorted((REPO_ROOT / "agents").glob("*.md")):
        front = path.read_text(encoding="utf-8").split("---")[1]
        assert not any(line.startswith("model:") for line in front.splitlines()), path.name


# AC7: no team member can change the step models.


@pytest.mark.spec008_AC7
@pytest.mark.parametrize("role", sorted(set(STEP_ROLES.values())))
def test_no_role_can_edit_the_step_models(tmp_path: Path, role: str) -> None:
    project = _project(tmp_path, 'review = "opus"')
    target = str(tmp_path / ".harness" / "project.toml")
    assert not decide(role, "Edit", {"file_path": target}, project).allowed
    assert not decide(role, "Bash", {"command": f"echo x >> {target}"}, project).allowed


# AC8: the template and the setup guide show the setting and the limits cost.


@pytest.mark.spec008_AC8
def test_the_template_shows_the_setting_with_an_example(tmp_path: Path) -> None:
    text = (REPO_ROOT / "project-template" / ".harness" / "project.toml").read_text("utf-8")
    assert "[models]" in text
    assert '# review = "opus"' in text
    assert "subscription limits faster" in text


@pytest.mark.spec008_AC8
def test_the_setup_guide_shows_the_setting_and_the_limits_cost() -> None:
    text = (REPO_ROOT / "docs" / "setup-guide.md").read_text("utf-8")
    assert "[models]" in text
    assert 'review = "opus"' in text
    assert "subscription limits faster" in text
