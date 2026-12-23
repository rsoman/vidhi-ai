"""Step definitions for features/run_records.feature (spec 002 AC12, AC31, AC43, AC44) and
features/gates.feature (spec 002 AC8, AC12, AC24; spec 001 AC13 to AC15) and
features/block_command.feature (spec 002 AC42, its own steps in block_steps.py) and
features/rule_command.feature (spec 006, its own steps in rule_steps.py) and
features/design_gates.feature (spec 009, its own steps in design_steps.py), which share the
PR, the fake Claude and the "owner runs harness-step" step."""

import json
import re
import shlex
from datetime import datetime
from pathlib import Path
from typing import cast
from urllib.parse import unquote

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.bdd.block_steps import *  # noqa: F403 (registers the block command steps)
from tests.bdd.design_steps import *  # noqa: F403 (registers the design gate steps)
from tests.bdd.rule_steps import *  # noqa: F403 (registers the ruling command steps)
from tests.fakes import BOT, REVIEW_LINES, FakeGitHub, approve_plan, with_result
from vidhi.core.context import PrContext
from vidhi.core.ledger import Finding, Ledger, save_ledger
from vidhi.core.markers import Marker
from vidhi.core.project import Project, load_project
from vidhi.core.rules import resolve_rules, rules_hash
from vidhi.core.run_record import harness_hash, read_run_records, vidhi_version
from vidhi.services.run_step import ClaudeRun, run_step

scenarios("run_records.feature")
scenarios("gates.feature")
scenarios("block_command.feature")
scenarios("rule_command.feature")
scenarios("design_gates.feature")

TRUSTED = frozenset({BOT, "the-owner"})
# The approvers unless a scenario names others: the owner alone, as HARNESS_OWNER="the-owner".
APPROVERS = frozenset({"the-owner"})


class FakeClaude:
    """Stands in for `claude -p ... --output-format stream-json --verbose`: returns the run's
    output, one JSON message per line, and remembers each call."""

    def __init__(self) -> None:
        self.output = ""
        self.calls: list[tuple[list[str], dict[str, str]]] = []

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        self.calls.append((command, env))
        return self.output


@pytest.fixture
def claude() -> FakeClaude:
    return FakeClaude()


@pytest.fixture
def state() -> dict[str, object]:
    return {}


@given(
    parsers.parse('the example project on PR {pr:d} with head "{head}"'),
    target_fixture="github",
)
def example_pr(example_repo: Path, pr: int, head: str, state: dict[str, object]) -> FakeGitHub:
    state["project"] = load_project(example_repo)
    return FakeGitHub(head_sha=head)


def _project(state: dict[str, object]) -> Project:
    project = state["project"]
    assert isinstance(project, Project)
    return project


def _result(subtype: str) -> str:
    return json.dumps(
        {
            "type": "result",
            "subtype": subtype,
            "num_turns": 12,
            "duration_ms": 90_000,
            "total_cost_usd": 0.042,
            "modelUsage": {
                "claude-sonnet-x": {
                    "inputTokens": 1000,
                    "outputTokens": 200,
                    "cacheReadInputTokens": 8000,
                    "cacheCreationInputTokens": 500,
                    "costUSD": 0.04,
                },
                "claude-haiku-x": {
                    "inputTokens": 500,
                    "outputTokens": 100,
                    "cacheReadInputTokens": 1000,
                    "cacheCreationInputTokens": 200,
                    "costUSD": 0.002,
                },
            },
        }
    )


@given("Claude finishes the run with 12 turns in 90 seconds using two models")
def claude_success(claude: FakeClaude) -> None:
    claude.output = _result("success")


@given("Claude ends the run without a result message")
def claude_no_result(claude: FakeClaude) -> None:
    claude.output = "Error: something went wrong before the run started"


@given("Claude stops the run at its turn cap")
def claude_max_turns(claude: FakeClaude) -> None:
    claude.output = _result("error_max_turns")


@given(parsers.parse('PR {pr:d} already has a run record for step "{step}"'))
def existing_record(github: FakeGitHub, state: dict[str, object], step: str) -> None:
    github.post_as(
        BOT,
        f"<!-- harness-run v1 project=example role=lead-engineer step={step} round=1 "
        "harness=h1 head=abc0000 turns=3 duration_s=10 in=1 out=1 cache_read=0 cache_write=0 "
        "est_usd=0.0010 outcome=ok -->",
    )


@given(parsers.parse('PR {pr:d} already has {count:d} run records for step "{step}"'))
def existing_records(github: FakeGitHub, count: int, step: str) -> None:
    for number in range(1, count + 1):
        github.post_as(
            BOT,
            f"<!-- harness-run v1 project=example role=engineer step={step} round={number} "
            "harness=h1 head=abc0000 turns=3 duration_s=10 in=1 out=1 cache_read=0 "
            "cache_write=0 est_usd=0.0010 outcome=ok -->",
        )


@given(parsers.parse('"{author}" commented "{text}"'))
def commented(github: FakeGitHub, author: str, text: str) -> None:
    github.post_as(author, text)


@given("the plan is approved")
def plan_approved(github: FakeGitHub) -> None:
    """A finished plan run and the owner's approval of it."""
    approve_plan(github)


@then(parsers.parse('PR {pr:d} is labelled "{label}"'))
def labelled(github: FakeGitHub, label: str) -> None:
    assert label in github.labels


def _test_finding(blocking: bool) -> Finding:
    return Finding(
        id="T1",
        step="review-tests",
        round=1,
        blocking=blocking,
        confidence="high",
        rule="AC3",
        file=None,
        line_start=None,
        line_end=None,
        evidence="AC3 has no scenario",
    )


@given("the ledger has no open blocking test finding")
def no_blocking_t(github: FakeGitHub) -> None:
    save_ledger(github, pr=7, ledger=Ledger().add(_test_finding(False)), project="example")


@given(parsers.parse('the ledger has an open blocking test finding "{finding_id}"'))
def blocking_t(github: FakeGitHub, finding_id: str) -> None:
    save_ledger(github, pr=7, ledger=Ledger().add(_test_finding(True)), project="example")


@given(parsers.parse('the approvers are "{names}"'))
def approvers_are(state: dict[str, object], names: str) -> None:
    """The project names these approvers (comma separated), as the owner variable would."""
    state["approvers"] = frozenset(name.strip() for name in names.split(","))


@given("no approver is named")
def no_approver(state: dict[str, object]) -> None:
    """The owner variable is empty or unset: approvers() gives an empty set."""
    state["approvers"] = frozenset()


def _approvers(state: dict[str, object]) -> frozenset[str]:
    """The scenario's approvers, the owner alone by default."""
    approvers = state.get("approvers", APPROVERS)
    assert isinstance(approvers, frozenset)
    return cast(frozenset[str], approvers)


@when(parsers.parse('the owner runs "harness-step {step} {pr:d}"'))
def owner_runs(
    github: FakeGitHub,
    claude: FakeClaude,
    state: dict[str, object],
    step: str,
    pr: int,
) -> None:
    """Run one step on the fake PR and keep its exit code and what it printed to stderr."""
    approvers = _approvers(state)
    finishes = '"subtype": "success"' in claude.output
    team = with_result(github, step, claude) if finishes and step in REVIEW_LINES else claude
    outcome = run_step(
        step,
        pr,
        PrContext(_project(state), github, approvers, TRUSTED | approvers),
        ClaudeRun(team),
    )
    state["exit"], state["stderr"] = outcome.code, outcome.stderr


@then(parsers.parse('the refusal mentions "{text}"'))
def refusal_mentions(state: dict[str, object], text: str) -> None:
    """harness-step printed a refusal that names this text (a command, a finding, a variable)."""
    assert text in str(state["stderr"])


def _records(github: FakeGitHub) -> list[Marker]:
    return read_run_records(github.comments(7), project="example", trusted=TRUSTED)


@then(parsers.parse('Claude ran "{prompt}" with role "{role}"'))
def claude_ran(claude: FakeClaude, prompt: str, role: str) -> None:
    ((command, env),) = claude.calls
    assert prompt in command
    assert env["HARNESS_ROLE"] == role


@then(parsers.parse("PR {pr:d} has {count:d} run record"))
@then(parsers.parse("PR {pr:d} has {count:d} run records"))
def run_record_count(github: FakeGitHub, count: int) -> None:
    assert len(_records(github)) == count


@then(
    parsers.parse(
        'the run record has role "{role}", step "{step}", round "{number}" and outcome "{outcome}"'
    )
)
def record_fields(github: FakeGitHub, role: str, step: str, number: str, outcome: str) -> None:
    fields = _records(github)[-1].fields
    assert (fields["role"], fields["step"], fields["round"], fields["outcome"]) == (
        role,
        step,
        int(number),
        outcome,
    )


@then(
    parsers.parse(
        'the run record counts input "{tin}", output "{tout}", cache read "{cread}" and cache '
        'write "{cwrite}"'
    )
)
def record_tokens(github: FakeGitHub, tin: str, tout: str, cread: str, cwrite: str) -> None:
    fields = _records(github)[-1].fields
    assert (fields["in"], fields["out"], fields["cache_read"], fields["cache_write"]) == (
        int(tin),
        int(tout),
        int(cread),
        int(cwrite),
    )


@then(parsers.parse('the run record has est_usd "{value}"'))
def record_cost(github: FakeGitHub, value: str) -> None:
    assert _records(github)[-1].fields["est_usd"] == value


@then(parsers.parse('the newest run record has round "{number}"'))
def newest_round(github: FakeGitHub, number: str) -> None:
    assert _records(github)[-1].fields["round"] == int(number)


@then(parsers.parse('the run record has freeze "{sha}"'))
def has_freeze(github: FakeGitHub, sha: str) -> None:
    assert _records(github)[-1].fields.get("freeze") == sha


@then("the run record has no freeze point")
def no_freeze(github: FakeGitHub) -> None:
    assert "freeze" not in _records(github)[-1].fields


TOKEN = "ghp" + "_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"


@given("Claude finishes the run with a transcript that shows a token")
def claude_with_transcript(claude: FakeClaude, transcripts: Path) -> None:
    lines = [
        json.dumps({"type": "system", "subtype": "init", "model": "claude-sonnet-x"}),
        json.dumps({"type": "assistant", "message": {"content": f"found token {TOKEN} in .env"}}),
        _result("success"),
    ]
    claude.output = "\n".join(lines) + "\n"


@given("Claude finishes the run on Amazon Bedrock models")
def claude_on_bedrock(claude: FakeClaude) -> None:
    """A result whose models carry Bedrock's ids (an "anthropic." inference profile)."""
    data = json.loads(_result("success"))
    data["modelUsage"] = {
        f"us.anthropic.{name}-v1:0": usage for name, usage in data["modelUsage"].items()
    }
    claude.output = json.dumps(data)


@given(parsers.parse('Claude finishes the run with a model named "{name}"'))
def claude_odd_model(claude: FakeClaude, name: str) -> None:
    """A result whose only model name is the given text, as if Claude's output were crafted."""
    data = json.loads(_result("success"))
    data["modelUsage"] = {name: data["modelUsage"]["claude-sonnet-x"]}
    claude.output = json.dumps(data)


@then(parsers.parse('the run record has provider "{provider}" and every other run detail'))
def record_all_details(github: FakeGitHub, provider: str) -> None:
    """The provider, and each AC43/AC44 field present, whatever the provider."""
    fields = _records(github)[-1].fields
    assert fields["provider"] == provider
    for name in ("models", "command", "prompt", "started", "ended", "transcript"):
        assert name in fields, name


@then(parsers.parse('the run record has models "{models}"'))
def record_models(github: FakeGitHub, models: str) -> None:
    """The models field, decoded."""
    assert unquote(str(_records(github)[-1].fields["models"])) == models


@then(parsers.parse('the run record has outcome "{outcome}" and no field "{name}"'))
def record_no_field(github: FakeGitHub, outcome: str, name: str) -> None:
    """A field a crafted value tried to add is not there, and the real outcome stands."""
    fields = _records(github)[-1].fields
    assert fields["outcome"] == outcome
    assert name not in fields


@given("the transcript folder cannot be written")
def transcripts_blocked(transcripts: Path) -> None:
    # A file where the folder should be: no transcript can be created under it.
    transcripts.parent.mkdir(parents=True, exist_ok=True)
    transcripts.write_text("not a folder\n", encoding="utf-8")


@then(parsers.parse('the run record has provider "{provider}" and models "{models}"'))
def record_provider(github: FakeGitHub, provider: str, models: str) -> None:
    """The provider and the models, decoded."""
    fields = _records(github)[-1].fields
    assert (fields["provider"], unquote(str(fields["models"]))) == (provider, models)


@then(parsers.parse('the run record has the command Claude ran and the prompt "{prompt}"'))
def record_command(github: FakeGitHub, claude: FakeClaude, prompt: str) -> None:
    fields = _records(github)[-1].fields
    ((command, _),) = claude.calls
    # The exact words, with their boundaries: the prompt holds a space.
    # The record keeps the settings file's name without the folders on this computer.
    expected = list(command)
    expected[expected.index("--settings") + 1] = "team_settings.json"
    assert shlex.split(unquote(str(fields["command"]))) == expected
    assert unquote(str(fields["prompt"])) == prompt


@then("the run record has a start and an end time in UTC, the end not before the start")
def record_times(github: FakeGitHub) -> None:
    fields = _records(github)[-1].fields
    utc = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
    assert utc.fullmatch(str(fields["started"])) and utc.fullmatch(str(fields["ended"]))
    started = datetime.fromisoformat(str(fields["started"]))
    ended = datetime.fromisoformat(str(fields["ended"]))
    assert ended >= started


def _transcript_file(github: FakeGitHub, folder: Path) -> Path:
    """The transcript file the newest run record points at, inside the transcripts folder."""
    pointer = str(_records(github)[-1].fields["transcript"])
    assert pointer.startswith("local:")
    return folder / pointer.removeprefix("local:")


@then("the run record names a transcript file that holds every line of the run")
def transcript_kept(github: FakeGitHub, claude: FakeClaude, transcripts: Path) -> None:
    saved = _transcript_file(github, transcripts).read_text(encoding="utf-8").splitlines()
    assert len(saved) == len(claude.output.splitlines())
    assert json.loads(saved[-1])["type"] == "result"


@then("the transcript file does not hold the token")
def transcript_masked(github: FakeGitHub, transcripts: Path) -> None:
    text = _transcript_file(github, transcripts).read_text(encoding="utf-8")
    assert TOKEN not in text
    assert "[masked]" in text


@then(parsers.parse("no comment on PR {pr:d} holds the transcript"))
def transcript_not_posted(github: FakeGitHub, pr: int) -> None:
    assert not any("found token" in c.body for c in github.comments(pr))


@then("the run record says the transcript is missing")
def transcript_missing(github: FakeGitHub) -> None:
    assert _records(github)[-1].fields["transcript"] == "missing"


@then("the command fails")
def command_fails(state: dict[str, object]) -> None:
    assert state["exit"] != 0


@then("Claude did not run")
def claude_did_not_run(claude: FakeClaude) -> None:
    assert claude.calls == []


@pytest.fixture
def generic_rules(tmp_path: Path) -> Path:
    """A small generic rules folder: one core rule and one role rule."""
    rules = tmp_path / "generic-rules"
    (rules / "core").mkdir(parents=True)
    (rules / "roles").mkdir()
    (rules / "core" / "writing.md").write_text("Plain words.\n", encoding="utf-8")
    (rules / "roles" / "lead-engineer.md").write_text("Review against ACs.\n", encoding="utf-8")
    return rules


@given("the harness version of the example project")
def first_hash(state: dict[str, object], generic_rules: Path) -> None:
    project = _project(state)
    rules = project.root / ".harness" / "rules" / "core"
    rules.mkdir(parents=True)
    (rules / "tests.md").write_text("Test first.\n", encoding="utf-8")
    state["hash"] = harness_hash(project, step="implement", generic_dir=generic_rules)


@when("a project rule changes")
def rule_changes(state: dict[str, object]) -> None:
    path = _project(state).root / ".harness" / "rules" / "core" / "tests.md"
    path.write_text("Test first. Keep functions short.\n", encoding="utf-8")


@when("vidhi is upgraded")
def vidhi_upgraded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("vidhi.core.run_record.vidhi_version", lambda: "9.9.9")


@then("the harness version is different")
def hash_differs(state: dict[str, object], generic_rules: Path) -> None:
    now = harness_hash(_project(state), step="implement", generic_dir=generic_rules)
    assert now != state["hash"]


@when(parsers.parse('the owner runs "harness-step {step} {pr:d}" with the generic rules'))
def owner_runs_with_rules(
    github: FakeGitHub,
    claude: FakeClaude,
    state: dict[str, object],
    generic_rules: Path,
    step: str,
    pr: int,
) -> None:
    state["exit"] = run_step(
        step,
        pr,
        PrContext(_project(state), github, APPROVERS, TRUSTED),
        ClaudeRun(claude, generic_dir=generic_rules),
    ).code


@then(parsers.parse('the run record has the vidhi version and the rules hash of role "{role}"'))
def record_names_version_and_rules(
    github: FakeGitHub, state: dict[str, object], generic_rules: Path, role: str
) -> None:
    project = _project(state)
    expected = rules_hash(resolve_rules(generic_rules, project.root, project.stack, role))
    (record,) = _records(github)
    assert record.fields["vidhi"] == vidhi_version()
    assert record.fields["rules"] == expected
