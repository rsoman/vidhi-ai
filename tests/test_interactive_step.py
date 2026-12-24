"""The issue interview in the owner's terminal (spec 025, plan 025).

The issue step is the one step that takes a rough line instead of a number, and the one step that
runs Claude Code interactively, so the owner can answer the product owner's questions. These tests
check the command it builds, the environment it runs in, the checks it makes before Claude Code
starts, and that every other step still takes a number. A fake Claude stands in for Claude Code:
whether a live interview follows the skill is the owner's manual run (plan 025, check C4).
"""

import os
import re
import sys
import tomllib
from pathlib import Path

import pytest

from tests.conftest import write_settings
from vidhi.adapters.claude_cli import Claude
from vidhi.adapters.claude_interactive import claude_interactive_command, run_claude_interactive
from vidhi.cli import issue, step
from vidhi.core.base_list import team_settings
from vidhi.core.claude_sign_in import BOTH
from vidhi.core.outcome import Outcome
from vidhi.services.interactive_step import InteractiveRun, run_interactive_step
from vidhi.services.run_step import ClaudeRun

ROOT = Path(__file__).resolve().parents[1]
ISSUE_SKILL = ROOT / "skills" / "issue" / "SKILL.md"

# The owner's environment: their own GitHub sign-in, the agent App's token already minted, the
# Claude token and a secret that must never reach the run.
OWNER_ENV = {
    "PATH": "/usr/bin",
    "HOME": "/home/owner",
    "GITHUB_TOKEN": "owner-token",
    "VIDHI_AGENT_TOKEN": "app-token",
    "CLAUDE_CODE_OAUTH_TOKEN": "claude-token",
    "AWS_SECRET_ACCESS_KEY": "aws",
}


class FakeClaude:
    """Records each command and environment it is given, and ends with a set exit code.

    None as the code stands for a computer without Claude Code installed.
    """

    def __init__(self, code: int | None = 0) -> None:
        """Start with no runs and the exit code every run will end with."""
        self.code = code
        self.runs: list[tuple[list[str], dict[str, str]]] = []

    def __call__(self, command: list[str], env: dict[str, str]) -> int | None:
        """Remember the run and return the exit code."""
        self.runs.append((command, env))
        return self.code


def _run(
    folder: Path,
    claude: FakeClaude,
    *,
    line: str = "let learners save a lesson",
    short: bool = False,
    interactive: bool = True,
    environ: dict[str, str] | None = None,
) -> tuple[int, str]:
    """Run the issue step with the fake Claude; return the exit code and every printed line."""
    outcome = run_interactive_step(
        "issue",
        line,
        short=short,
        run=InteractiveRun(
            claude,
            interactive=interactive,
            folder=folder,
            environ=OWNER_ENV if environ is None else environ,
        ),
    )
    return outcome.code, "\n".join(item.text for item in outcome.lines)


def _folded(path: Path) -> str:
    """A file's text with whitespace runs folded to one space, so a wrap never splits a phrase."""
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8"))


@pytest.mark.spec025_AC1
def test_the_interactive_command_takes_the_line_and_is_not_headless() -> None:
    command = claude_interactive_command("/vidhi:issue let learners save a lesson", model="opus")
    assert command == [
        "claude", "/vidhi:issue let learners save a lesson", "--model", "opus",
        "--settings", team_settings(),
    ]  # fmt: skip
    assert "-p" not in command
    assert "--output-format" not in command


@pytest.mark.spec025_AC1
def test_the_issue_step_opens_claude_code_with_the_line(example_repo: Path) -> None:
    claude = FakeClaude()
    code, _ = _run(example_repo, claude)
    assert code == 0
    [(command, _env)] = claude.runs
    assert command[:2] == ["claude", "/vidhi:issue let learners save a lesson"]
    assert "-p" not in command


@pytest.mark.spec025_AC3
def test_the_interview_runs_as_the_product_owner_in_the_team_environment(
    example_repo: Path,
) -> None:
    claude = FakeClaude()
    _run(example_repo, claude)
    [(command, env)] = claude.runs
    assert env["HARNESS_ROLE"] == "product-owner"
    # The owner's sign-in and other secrets stay out, as in every team run.
    assert "GITHUB_TOKEN" not in env
    assert "AWS_SECRET_ACCESS_KEY" not in env
    assert env["HOME"] != "/home/owner"
    # The step's model, for the session and every subagent it starts.
    model = command[command.index("--model") + 1]
    assert env["CLAUDE_CODE_SUBAGENT_MODEL"] == model


@pytest.mark.spec025_AC4
def test_the_issue_is_created_under_the_agent_app(example_repo: Path) -> None:
    claude = FakeClaude()
    _run(example_repo, claude)
    [(_command, env)] = claude.runs
    assert env["GH_TOKEN"] == OWNER_ENV["VIDHI_AGENT_TOKEN"]


@pytest.mark.spec025_AC4
@pytest.mark.spec025_AC5
def test_the_skill_creates_only_on_yes_and_shows_the_link() -> None:
    text = _folded(ISSUE_SKILL)
    assert re.search(r"create it only after the owner says yes", text, re.IGNORECASE)
    assert re.search(r"report the issue link", text, re.IGNORECASE)
    assert re.search(r"leaves? .{0,60}before saying yes.{0,80}no issue", text, re.IGNORECASE)


@pytest.mark.spec025_AC2
def test_the_skill_asks_one_question_and_waits_and_says_how_to_start_it() -> None:
    text = _folded(ISSUE_SKILL)
    assert re.search(r"one question at a time and wait for the answer", text, re.IGNORECASE)
    assert re.search(r'harness-step issue (\[--short\] )?"<rough line>"', text)


@pytest.mark.spec025_AC6
def test_the_short_qa_is_asked_for_when_starting(example_repo: Path) -> None:
    claude = FakeClaude()
    _run(example_repo, claude, short=True)
    [(command, _env)] = claude.runs
    assert command[1] == "/vidhi:issue --short let learners save a lesson"


@pytest.mark.spec025_AC7
def test_no_line_stops_before_claude_code_starts(example_repo: Path) -> None:
    claude = FakeClaude()
    code, printed = _run(example_repo, claude, line="   ")
    assert code == 2
    assert claude.runs == []
    assert 'harness-step issue "<rough line>"' in printed


@pytest.mark.spec025_AC8
def test_no_terminal_stops_and_names_the_terminal_and_the_interview_label(
    example_repo: Path,
) -> None:
    claude = FakeClaude()
    code, printed = _run(example_repo, claude, interactive=False)
    assert code == 2
    assert claude.runs == []
    assert "terminal" in printed
    assert "`interview` label" in printed


@pytest.mark.spec025_AC8
def test_a_github_workflow_stops_even_with_a_terminal(example_repo: Path) -> None:
    claude = FakeClaude()
    code, printed = _run(example_repo, claude, environ={**OWNER_ENV, "GITHUB_ACTIONS": "true"})
    assert code == 2
    assert claude.runs == []
    assert "GitHub workflow" in printed


@pytest.mark.spec025_AC7
@pytest.mark.spec025_AC8
@pytest.mark.spec025_AC9
def test_every_problem_is_named_at_once(tmp_path: Path) -> None:
    (tmp_path / ".harness").mkdir()
    (tmp_path / ".harness" / "project.toml").write_text("not = [valid", encoding="utf-8")
    claude = FakeClaude()
    code, printed = _run(
        tmp_path,
        claude,
        line="",
        interactive=False,
        environ={**OWNER_ENV, "GITHUB_ACTIONS": "true"},
    )
    assert code == 2
    assert claude.runs == []
    problems = [line for line in printed.splitlines() if line.startswith("- ")]
    assert len(problems) == 4, printed
    assert ".harness/project.toml" in printed


@pytest.mark.spec025_AC9
def test_no_agent_app_access_stops_before_claude_code_starts(example_repo: Path) -> None:
    claude = FakeClaude()
    environ = {name: value for name, value in OWNER_ENV.items() if name != "VIDHI_AGENT_TOKEN"}
    code, printed = _run(example_repo, claude, environ=environ)
    assert code == 2
    assert claude.runs == []
    assert "VIDHI_AGENT_KEY_FILE" in printed


@pytest.mark.spec025_AC9
def test_an_agent_key_that_cannot_be_read_is_named(example_repo: Path, tmp_path: Path) -> None:
    claude = FakeClaude()
    environ = {name: value for name, value in OWNER_ENV.items() if name != "VIDHI_AGENT_TOKEN"}
    environ |= {
        "VIDHI_AGENT_KEY_FILE": str(tmp_path / "missing.pem"),
        "VIDHI_AGENT_APP_ID": "1",
    }
    code, printed = _run(example_repo, claude, environ=environ)
    assert code == 2
    assert claude.runs == []
    assert "VIDHI_AGENT_KEY_FILE" in printed


def test_claude_code_missing_or_failing_fails_the_step(example_repo: Path) -> None:
    code, printed = _run(example_repo, FakeClaude(code=None))
    assert code == 1
    assert "not on PATH" in printed
    code, printed = _run(example_repo, FakeClaude(code=3))
    assert code == 1
    assert "exit code 3" in printed


@pytest.mark.spec025_AC1
def test_harness_step_issue_takes_the_words_as_the_line(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, bool]] = []

    def fake(_step: str, line: str, *, short: bool, **_: object) -> object:
        """Remember the line and the short flag, and end like a clean run."""
        seen.append((line, short))
        return Outcome()

    monkeypatch.chdir(example_repo)
    monkeypatch.setattr(step, "run_interactive_step", fake)
    monkeypatch.setattr("sys.argv", ["harness-step", "issue", "--short", "save", "a lesson"])
    with pytest.raises(SystemExit) as exit_info:
        step.main()
    assert exit_info.value.code == 0
    assert seen == [("save a lesson", True)]


@pytest.mark.spec025_AC1
@pytest.mark.parametrize("folder", ["", "checkout"])
def test_the_interview_loads_the_plugin_from_the_folder_the_owner_names(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch, folder: str
) -> None:
    seen: list[Path | None] = []

    def fake(_step: str, _line: str, *, run: InteractiveRun, **_: object) -> Outcome:
        """Remember the plugin folder and end like a clean run."""
        seen.append(run.plugin_dir)
        return Outcome()

    monkeypatch.chdir(example_repo)
    monkeypatch.setenv("VIDHI_PLUGIN_DIR", folder)
    monkeypatch.setattr(step, "run_interactive_step", fake)
    monkeypatch.setattr("sys.argv", ["harness-step", "issue", "save a lesson"])
    with pytest.raises(SystemExit):
        step.main()
    assert seen == [Path(folder) if folder else None]


@pytest.mark.spec025_AC10
def test_a_step_run_by_number_loads_the_plugin_from_the_folder_the_owner_names(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Path | None] = []

    def fake(_name: str, _pr: int, _context: object, run: ClaudeRun[Claude]) -> Outcome:
        """Remember the plugin folder and end like a clean run."""
        seen.append(run.plugin_dir)
        return Outcome()

    write_settings(example_repo)
    monkeypatch.chdir(example_repo)
    monkeypatch.setenv("GITHUB_TOKEN", "owner-token")
    monkeypatch.setenv("VIDHI_PLUGIN_DIR", "checkout")
    monkeypatch.setattr(step, "run_step", fake)
    monkeypatch.setattr(step, "ran_by_from_sign_in", lambda _github: "the-owner")
    monkeypatch.setattr("sys.argv", ["harness-step", "spec", "164"])
    with pytest.raises(SystemExit):
        step.main()
    assert seen == [Path("checkout")]


@pytest.mark.spec025_AC10
def test_every_other_step_still_runs_by_number(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, int]] = []

    def fake(name: str, pr: int, *_: object, **__: object) -> object:
        """Remember the step and its number, and end like a clean run."""
        seen.append((name, pr))
        return Outcome()

    write_settings(example_repo)
    monkeypatch.chdir(example_repo)
    monkeypatch.setenv("GITHUB_TOKEN", "owner-token")
    monkeypatch.setenv("VIDHI_RULES_DIR", str(ROOT / "rules"))
    monkeypatch.setattr(step, "run_step", fake)
    monkeypatch.setattr("sys.argv", ["harness-step", "review", "12"])
    with pytest.raises(SystemExit) as exit_info:
        step.main()
    assert exit_info.value.code == 0
    assert seen == [("review", 12)]
    monkeypatch.setattr("sys.argv", ["harness-step", "review", "a rough line"])
    with pytest.raises(SystemExit) as exit_info:
        step.main()
    assert exit_info.value.code == 2


def test_the_runner_returns_the_exit_code_or_none_without_claude_code(tmp_path: Path) -> None:
    script = tmp_path / "ends_with_four.py"
    script.write_text("raise SystemExit(4)\n", encoding="utf-8")
    assert run_claude_interactive([sys.executable, str(script)], dict(os.environ)) == 4
    assert run_claude_interactive([str(tmp_path / "no-such-claude")], {}) is None


def test_a_plugin_folder_is_passed_on() -> None:
    command = claude_interactive_command("/vidhi:issue x", model="opus", plugin_dir=Path("/p"))
    assert command[-2:] == ["--plugin-dir", str(Path("/p"))]


@pytest.mark.spec044_AC2
def test_the_create_command_ships_as_its_own_entry_point() -> None:
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["scripts"]
    assert scripts["harness-issue"] == "vidhi.cli.issue:main"
    assert callable(getattr(issue, "main", None))


@pytest.mark.spec044_AC2
def test_the_interview_creates_its_issue_through_the_command() -> None:
    step_ten = _folded(ISSUE_SKILL).split(" 10. ")[1].split(" 11. ")[0]
    assert "harness-issue create" in step_ten
    assert "-f title=" not in step_ten


def test_with_both_sign_ins_the_terminal_step_does_not_open(example_repo: Path) -> None:
    claude = FakeClaude()
    both = {**OWNER_ENV, "ANTHROPIC_API_KEY": "sk-ant-test"}
    code, printed = _run(example_repo, claude, environ=both)
    assert code == 2
    assert claude.runs == []
    assert BOTH in printed
