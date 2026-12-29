"""No team run without the harness's plugin, and an unfinished run says why (spec 027).

The plugin carries the team's rules and the guard on every tool call. These tests prove that a
step whose run would not load the plugin stops before Claude does any work, and that a run that
does not finish shows the team's last message, masked and capped before it is written anywhere.
"""

import json
from pathlib import Path

import pytest

from tests.fakes import BOT, FakeGitHub, with_result
from vidhi.core.context import PrContext
from vidhi.core.project import load_project
from vidhi.core.run_output import CAP, loaded_plugins, shown_last_words
from vidhi.services import plugin_check
from vidhi.services.interactive_step import InteractiveRun, run_interactive_step
from vidhi.services.run_step import ClaudeRun, run_step

# A token shape the secret patterns know, so masking can be seen.
SECRET = "ghp_" + "a" * 36


def _init(*plugins: str) -> str:
    """The first line Claude Code prints with stream-json: the session's init, naming plugins."""
    listed = [{"name": name, "path": "builtin", "source": f"{name}@builtin"} for name in plugins]
    return json.dumps({"type": "system", "subtype": "init", "plugins": listed})


def _result(text: str, *, subtype: str = "success", error: bool = False) -> str:
    """Claude Code's result line, with the final text the team wrote."""
    return json.dumps(
        {"type": "result", "subtype": subtype, "is_error": error, "num_turns": 4, "result": text}
    )


def _assistant(text: str) -> str:
    """One assistant message holding only text."""
    message = {"role": "assistant", "content": [{"type": "text", "text": text}]}
    return json.dumps({"type": "assistant", "message": message})


def _context(root: Path, github: FakeGitHub) -> PrContext[FakeGitHub]:
    """The example project's context, trusting the agent App only."""
    return PrContext(load_project(root), github, frozenset(), frozenset({BOT}))


@pytest.fixture
def no_plugin(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """A preflight that finds only Claude Code's built-in plugins; returns the commands it ran."""
    ran: list[list[str]] = []

    def preflight(command: list[str], env: dict[str, str]) -> str:
        ran.append(command)
        return _init("cc-plugin-telemetry") + "\n" + _result("")

    monkeypatch.setattr(plugin_check, "PREFLIGHT", preflight)
    return ran


@pytest.mark.spec027_AC1
def test_the_plugin_is_found_in_the_init_line() -> None:
    output = "\n".join((_init("vidhi", "cc-plugin-telemetry"), _result("done")))
    assert loaded_plugins(output) == ("vidhi", "cc-plugin-telemetry")


@pytest.mark.spec027_AC1
def test_output_with_no_init_line_lists_no_plugin() -> None:
    assert loaded_plugins(_result("done")) == ()
    assert loaded_plugins("not json at all") == ()


@pytest.mark.spec027_AC1
def test_the_check_asks_claude_code_with_the_runs_own_plugin_folder_and_no_model_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[list[str]] = []

    def preflight(command: list[str], env: dict[str, str]) -> str:
        seen.append(command)
        return _init("vidhi")

    monkeypatch.setattr(plugin_check, "PREFLIGHT", preflight)
    problem = plugin_check.plugin_problem(
        "review", model="sonnet", plugin_dir=Path("/runner/vidhi"), env={}
    )
    assert problem is None
    (command,) = seen
    # A built-in command that Claude Code answers itself: no model turn, no tool.
    assert command[command.index("-p") + 1] == "/usage"
    assert command[command.index("--plugin-dir") + 1] == str(Path("/runner/vidhi"))


@pytest.mark.spec027_AC1
@pytest.mark.spec027_AC2
def test_a_step_without_the_plugin_stops_before_claude_runs(
    git_repo: Path, no_plugin: list[list[str]]
) -> None:
    calls: list[list[str]] = []

    def claude(command: list[str], env: dict[str, str]) -> str:
        calls.append(command)
        return _result("should never run")

    github = FakeGitHub()
    outcome = run_step("review", 7, _context(git_repo, github), ClaudeRun(claude))
    assert calls == []
    assert len(no_plugin) == 1
    assert outcome.code == 1
    assert "harness's plugin did not load" in outcome.stderr
    assert "'review'" in outcome.stderr
    assert "VIDHI_PLUGIN_DIR" in outcome.stderr or "setup guide" in outcome.stderr


@pytest.mark.spec027_AC2
def test_a_step_without_the_plugin_changes_no_findings_or_labels(
    git_repo: Path, no_plugin: list[list[str]]
) -> None:
    """A step that cannot load the plugin changes no findings and no labels."""
    github = FakeGitHub()
    run_step("review", 7, _context(git_repo, github), ClaudeRun(lambda c, e: _result("x")))
    # Only the run record and the status comment are posted: no ledger, no label change.
    kinds = ("harness-run v1", "harness-status v1")
    assert all(any(kind in comment.body for kind in kinds) for comment in github.stored)
    assert github.events == []


@pytest.mark.spec027_AC3
def test_a_step_without_the_plugin_leaves_a_failed_run_record(
    git_repo: Path, no_plugin: list[list[str]]
) -> None:
    github = FakeGitHub()
    run_step("review", 7, _context(git_repo, github), ClaudeRun(lambda c, e: _result("x")))
    (record,) = [c.body for c in github.stored if "harness-run v1" in c.body]
    assert "outcome=error" in record
    assert "plugin" in record.lower()


@pytest.mark.spec027_AC1
def test_the_interview_in_the_terminal_checks_the_plugin_too(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(plugin_check, "PREFLIGHT", lambda command, env: "")
    opened: list[list[str]] = []
    owner = {"CLAUDE_CODE_OAUTH_TOKEN": "claude-token", "VIDHI_AGENT_TOKEN": "app-token"}
    run = InteractiveRun(
        lambda command, env: opened.append(command) or 0,
        interactive=True,
        folder=example_repo,
        environ=owner,
    )
    outcome = run_interactive_step("issue", "save a lesson", short=False, run=run)
    assert outcome.code == 1
    assert opened == []


@pytest.mark.spec027_AC4
def test_an_unfinished_run_shows_the_teams_last_message(
    git_repo: Path,
) -> None:
    def claude(command: list[str], env: dict[str, str]) -> str:
        return "\n".join(
            (
                _init("vidhi"),
                _assistant("Looking at the issue."),
                _result("The skill is not installed, so I stopped.", subtype="error_max_turns",
                        error=True),
            )
        )  # fmt: skip

    outcome = run_step("review", 7, _context(git_repo, FakeGitHub()), ClaudeRun(claude))
    assert outcome.code == 1
    assert "The team's last message:" in outcome.stderr
    assert "The skill is not installed, so I stopped." in outcome.stderr


@pytest.mark.spec027_AC4
def test_a_run_with_no_result_line_shows_the_last_assistant_text(git_repo: Path) -> None:
    def claude(command: list[str], env: dict[str, str]) -> str:
        return "\n".join((_init("vidhi"), _assistant("I could not read the PR.")))

    outcome = run_step("review", 7, _context(git_repo, FakeGitHub()), ClaudeRun(claude))
    assert outcome.code == 1
    assert "I could not read the PR." in outcome.stderr


@pytest.mark.spec027_AC5
def test_the_last_message_is_masked_and_capped_before_it_is_written() -> None:
    long = "x" * (CAP + 500)
    shown = shown_last_words(f"token {SECRET} then {long}", known=())
    assert SECRET not in shown
    assert "[masked]" in shown
    assert len(shown) <= CAP + 200
    assert "cut" in shown


@pytest.mark.spec027_AC5
def test_a_known_token_is_masked_even_without_a_pattern() -> None:
    shown = shown_last_words("my token is plain-token-value-123", known=("plain-token-value-123",))
    assert "plain-token-value-123" not in shown


@pytest.mark.spec027_AC5
def test_the_unmasked_message_never_reaches_the_steps_output(git_repo: Path) -> None:
    def claude(command: list[str], env: dict[str, str]) -> str:
        return "\n".join((_init("vidhi"), _result(f"found {SECRET}", subtype="error", error=True)))

    outcome = run_step("review", 7, _context(git_repo, FakeGitHub()), ClaudeRun(claude))
    assert SECRET not in outcome.stderr
    assert SECRET not in outcome.stdout


@pytest.mark.spec027_AC6
def test_a_run_with_no_message_says_there_was_none() -> None:
    assert "no message" in shown_last_words(None, known=()).lower()
    assert "no message" in shown_last_words("   ", known=()).lower()


@pytest.mark.spec027_AC7
def test_a_finished_run_shows_no_extra_message(git_repo: Path) -> None:
    def claude(command: list[str], env: dict[str, str]) -> str:
        return "\n".join((_init("vidhi"), _result("All done.")))

    github = FakeGitHub()
    run = ClaudeRun(with_result(github, "review", claude))
    outcome = run_step("review", 7, _context(git_repo, github), run)
    assert outcome.code == 0
    assert "last message" not in outcome.stderr


# The architecture review's last message is tested by behaviour in test_architecture_review.py.


@pytest.mark.spec027_AC8
def test_no_project_template_file_changes_for_this() -> None:
    template = Path("project-template")
    assert not any("plugin_check" in p.read_text("utf-8") for p in template.rglob("*.yml"))
