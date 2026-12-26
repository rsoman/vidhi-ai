"""A run uses a Claude subscription or an API key, never both.

GitHub and Claude are stand-ins, and no real key is used anywhere.
"""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.conftest import write_settings
from tests.fakes import BOT, FakeGitHub
from vidhi.adapters import local_runs
from vidhi.adapters.claude_cli import minimal_env
from vidhi.core.claude_sign_in import (
    API_KEY,
    BOTH,
    CANNOT_TELL,
    MISSING,
    SUBSCRIPTION,
    Kind,
    SignIn,
    choose,
    kind_given,
)
from vidhi.core.context import PrContext
from vidhi.core.outcome import Outcome
from vidhi.core.project import Runner, load_project
from vidhi.core.run_record import read_run_records
from vidhi.services import sign_in
from vidhi.services.pipeline_refusal import NO_MORE_WORK
from vidhi.services.review import CLAUDE_REFUSED
from vidhi.services.run_step import ClaudeRun, run_step
from vidhi.services.test_runner import CheckRun

KEY = "sk-ant-test-000000000000000000000000"
SUB_VALUE = "claude-token"
ON_GITHUB = {"GITHUB_ACTIONS": "true"}
TRUSTED = frozenset({BOT, "the-owner"})


def _never() -> str:
    """A saved sign-in check that must not be needed."""
    raise AssertionError("the saved sign-in was checked")


@pytest.mark.parametrize(
    ("environ", "kind", "problem"),
    [
        ({**ON_GITHUB, "CLAUDE_CODE_OAUTH_TOKEN": SUB_VALUE}, SUBSCRIPTION, ""),
        ({**ON_GITHUB, "ANTHROPIC_API_KEY": KEY}, API_KEY, ""),
        ({**ON_GITHUB, "ANTHROPIC_API_KEY": KEY, "CLAUDE_CODE_OAUTH_TOKEN": SUB_VALUE}, None, BOTH),
        ({**ON_GITHUB, "ANTHROPIC_API_KEY": "", "CLAUDE_CODE_OAUTH_TOKEN": " "}, None, MISSING),
        ({"CLAUDE_CODE_OAUTH_TOKEN": SUB_VALUE, "ANTHROPIC_API_KEY": ""}, SUBSCRIPTION, ""),
        ({"CLAUDE_CODE_OAUTH_TOKEN": SUB_VALUE, "ANTHROPIC_API_KEY": KEY}, None, BOTH),
    ],
)
def test_the_variables_decide_without_looking_for_a_saved_sign_in(
    environ: dict[str, str], kind: str, problem: str
) -> None:
    choice = choose(environ, saved=_never)
    assert (choice.kind, choice.problem) == (kind, problem)


@pytest.mark.parametrize(
    ("environ", "saved", "kind", "problem"),
    [
        ({"ANTHROPIC_API_KEY": KEY}, "none", API_KEY, ""),
        ({"ANTHROPIC_API_KEY": KEY}, "claude.ai", None, BOTH),
        ({"ANTHROPIC_API_KEY": KEY}, "", None, CANNOT_TELL),
        ({"ANTHROPIC_API_KEY": KEY}, "something-new", None, CANNOT_TELL),
        ({}, "claude.ai", SUBSCRIPTION, ""),
        ({}, "oauth_token", SUBSCRIPTION, ""),
        # A key named in Claude Code's own settings is a key, and is said to be one.
        ({}, "api_key", API_KEY, ""),
        ({}, "api_key_helper", API_KEY, ""),
        # Signed in some other way: it runs as before, without calling it a subscription.
        ({}, "something-new", None, ""),
        ({}, "none", None, MISSING),
        ({}, "", None, MISSING),
    ],
)
def test_on_a_computer_the_saved_sign_in_counts(
    environ: dict[str, str], saved: str, kind: str, problem: str
) -> None:
    choice = choose(environ, saved=lambda: saved)
    assert (choice.kind, choice.problem) == (kind, problem)


@pytest.mark.parametrize(
    ("sign", "expected"),
    [
        (SUBSCRIPTION, {"CLAUDE_CODE_OAUTH_TOKEN": SUB_VALUE}),
        (API_KEY, {"ANTHROPIC_API_KEY": KEY}),
        (None, {}),
    ],
)
def test_claude_gets_only_the_sign_in_in_use(sign: Kind | None, expected: dict[str, str]) -> None:
    source = {"CLAUDE_CODE_OAUTH_TOKEN": SUB_VALUE, "ANTHROPIC_API_KEY": KEY}
    env = minimal_env(source, role="engineer", gh_config=Path("/gh"), sign_in=SignIn(sign))
    assert {name: env[name] for name in source if name in env} == expected


def test_an_empty_token_is_not_passed_on() -> None:
    env = minimal_env({"CLAUDE_CODE_OAUTH_TOKEN": ""}, role="engineer", gh_config=Path("/gh"))
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in env


class Claude:
    """Stands in for Claude: keeps each environment and answers with the given text."""

    def __init__(self, text: str = "Done.") -> None:
        """Answer every run with text."""
        self.text = text
        self.envs: list[dict[str, str]] = []

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Record the call and give a successful result."""
        self.envs.append(env)
        result: dict[str, Any] = {
            "type": "result",
            "subtype": "success",
            "is_error": False,
            "num_turns": 1,
            "result": self.text,
        }
        return json.dumps(result)


def _run(root: Path, claude: Claude) -> tuple[FakeGitHub, Outcome]:
    """Run the review step on PR 7."""
    write_settings(root)
    github = FakeGitHub()
    context = PrContext(load_project(root), github, frozenset(), TRUSTED)
    return github, run_step("review", 7, context, ClaudeRun(claude))


def _set(monkeypatch: pytest.MonkeyPatch, **values: str) -> None:
    """Set exactly these sign-in variables for this run."""
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_with_both_no_step_runs_and_nothing_is_posted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set(monkeypatch, ANTHROPIC_API_KEY=KEY, CLAUDE_CODE_OAUTH_TOKEN=SUB_VALUE)
    claude = Claude()
    github, outcome = _run(tmp_path, claude)
    assert outcome.code == 1
    assert BOTH in [line.text for line in outcome.lines]
    assert claude.envs == []
    assert github.comments(7) == []


def test_a_key_run_says_it_is_billed_and_records_it_without_the_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _set(monkeypatch, ANTHROPIC_API_KEY=KEY)
    monkeypatch.setattr(sign_in, "SAVED", lambda environ: "none")
    said_before: list[bool] = []

    class Watching(Claude):
        """Notes whether the billing line was already out when Claude started."""

        def __call__(self, command: list[str], env: dict[str, str]) -> str:
            said_before.append(API_KEY.billed in caplog.text)
            return super().__call__(command, env)

    claude = Watching(f"my key is {KEY}")
    github, outcome = _run(tmp_path, claude)
    assert claude.envs[0]["ANTHROPIC_API_KEY"] == KEY
    assert said_before == [True]
    assert KEY not in outcome.last_message
    posted = "\n".join(comment.body for comment in github.comments(7))
    assert KEY not in posted and "Used an API key." in posted
    (record,) = read_run_records(github.comments(7), project="example", trusted=TRUSTED)
    assert record.fields["sign_in"] == API_KEY.name


def test_a_subscription_run_is_recorded_as_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set(monkeypatch, CLAUDE_CODE_OAUTH_TOKEN=SUB_VALUE)
    github, _ = _run(tmp_path, Claude())
    (record,) = read_run_records(github.comments(7), project="example", trusted=TRUSTED)
    assert record.fields["sign_in"] == SUBSCRIPTION.name


@pytest.mark.parametrize("said", ["Credit balance is too low", "You have hit your spend limit"])
def test_a_key_without_credit_or_over_its_limit_counts_as_refused(said: str) -> None:
    assert NO_MORE_WORK.search(said)
    assert CLAUDE_REFUSED.search(said)


@pytest.mark.parametrize(
    ("environ", "advice"),
    [
        ({"ANTHROPIC_API_KEY": KEY}, API_KEY.next_step),
        ({"CLAUDE_CODE_OAUTH_TOKEN": SUB_VALUE}, "CLAUDE_CODE_OAUTH_TOKEN"),
    ],
)
def test_a_halted_pipeline_names_the_sign_in_to_look_at(
    environ: dict[str, str], advice: str
) -> None:
    assert advice in kind_given(environ).next_step


def test_a_fix_is_tested_without_any_claude_sign_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The test runs of a fix proof are given no sign-in of any kind."""
    _set(monkeypatch, ANTHROPIC_API_KEY=KEY, CLAUDE_CODE_OAUTH_TOKEN=SUB_VALUE)
    seen: list[dict[str, str]] = []
    monkeypatch.setattr(local_runs, "run_limited", lambda command, **said: seen.append(said) or 0)
    runner = Runner("tests/", ".", ("pytest", "{path}"))
    assert CheckRun().run(tmp_path, runner, "tests/test_a.py").passed
    env = seen[0]["env"]
    assert "ANTHROPIC_API_KEY" not in env and "CLAUDE_CODE_OAUTH_TOKEN" not in env


# What a signed-in subscriber's computer printed, with the personal fields left out.
SIGNED_IN = (Path(__file__).parent / "fixtures" / "claude_auth_status_subscription.json").read_text(
    encoding="utf-8"
)


@pytest.mark.parametrize(
    ("printed", "code", "method"),
    [
        (SIGNED_IN, 0, "claude.ai"),
        ('{"loggedIn": false, "authMethod": "none"}', 1, "none"),
        ("not json", 0, ""),
        ("[]", 0, ""),
    ],
)
def test_the_saved_sign_in_is_read_without_the_token_or_the_key(
    monkeypatch: pytest.MonkeyPatch, printed: str, code: int, method: str
) -> None:
    seen: list[dict[str, str]] = []

    def claude(command: list[str], *, env: dict[str, str], **rest: object) -> object:
        """Stands in for `claude auth status`."""
        seen.append(env)
        return subprocess.CompletedProcess(command, code, printed, "")

    monkeypatch.setattr(subprocess, "run", claude)
    environ = {"CLAUDE_CODE_OAUTH_TOKEN": SUB_VALUE, "ANTHROPIC_API_KEY": KEY}
    assert sign_in._saved(environ) == method
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in seen[0] and "ANTHROPIC_API_KEY" not in seen[0]
