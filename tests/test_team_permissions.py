"""Team runs may use the tools their rules allow (spec 028).

The guard approves the calls it allows in a team run, so Claude Code does not refuse them for want
of a person to approve. A short base list is refused by the guard and by Claude Code itself.
"""

import io
import json
from pathlib import Path

import pytest

from vidhi.adapters.claude_cli import claude_command
from vidhi.adapters.claude_interactive import claude_interactive_command
from vidhi.cli.hook import run_event
from vidhi.core.base_list import deny_rules
from vidhi.core.guard import decide
from vidhi.core.project import load_project

PLUGIN = "/home/runner/work/_temp/vidhi"


def _hook(
    root: Path, role: str | None, tool: str, tool_input: dict[str, str]
) -> tuple[int, str, str]:
    """Send one tool call to the hook; return its exit code, what it printed and its error text."""
    event = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input}
    stdout, stderr = io.StringIO(), io.StringIO()
    code = run_event(
        io.StringIO(json.dumps(event)), stdout, stderr, role=role, project_dir=root, rules_dir=None
    )
    return code, stdout.getvalue(), stderr.getvalue()


def _approved(printed: str) -> bool:
    """True when the hook told Claude Code to let the call go ahead."""
    if not printed.strip():
        return False
    answer = json.loads(printed)["hookSpecificOutput"]
    return answer["hookEventName"] == "PreToolUse" and answer["permissionDecision"] == "allow"


def _settings(command: list[str]) -> dict[str, object]:
    """The settings file a command line passes to Claude Code with --settings, read."""
    return json.loads(Path(command[command.index("--settings") + 1]).read_text(encoding="utf-8"))


@pytest.mark.spec028_AC1
@pytest.mark.parametrize(
    ("tool", "tool_input"),
    [
        ("Bash", {"command": f"uvx --from {PLUGIN} harness-rules show lead-engineer --step"}),
        ("Bash", {"command": "gh api repos/acme/example/issues/118"}),
        ("Read", {"file_path": f"{PLUGIN}/agents/lead-engineer.md"}),
    ],
)
def test_a_call_the_guard_allows_is_approved_in_a_team_run(
    example_repo: Path, tool: str, tool_input: dict[str, str]
) -> None:
    code, printed, _ = _hook(example_repo, "lead-engineer", tool, tool_input)
    assert code == 0
    assert _approved(printed)


@pytest.mark.spec028_AC2
def test_a_call_the_guard_blocks_stays_blocked(example_repo: Path) -> None:
    write = {"file_path": str(example_repo / "docs/adr/0001.md")}
    code, printed, reason = _hook(example_repo, "engineer", "Write", write)
    assert code == 2
    assert not _approved(printed)
    assert "Harness guard" in reason


@pytest.mark.spec028_AC3
def test_a_call_the_guard_cannot_read_is_not_approved(example_repo: Path) -> None:
    stdout, stderr = io.StringIO(), io.StringIO()
    code = run_event(
        io.StringIO("{not json"), stdout, stderr, role="engineer", project_dir=example_repo,
        rules_dir=None,
    )  # fmt: skip
    assert code == 2
    assert not _approved(stdout.getvalue())


@pytest.mark.spec028_AC3
def test_a_guard_without_project_settings_approves_nothing(tmp_path: Path) -> None:
    code, printed, _ = _hook(tmp_path, "engineer", "Bash", {"command": "ls"})
    assert code == 2
    assert not _approved(printed)


@pytest.mark.spec028_AC3
def test_the_guard_hook_blocks_when_it_fails_to_start() -> None:
    hooks = json.loads(Path("hooks/hooks.json").read_text(encoding="utf-8"))
    (entry,) = hooks["hooks"]["PreToolUse"]
    assert all(hook.get("onFailure") == "block" for hook in entry["hooks"])


@pytest.mark.spec028_AC4
@pytest.mark.parametrize(
    "rule",
    [
        "Bash(curl *)", "Bash(wget *)", "Bash(nc *)", "Bash(ssh *)", "Bash(scp *)",
        "Bash(sudo *)", "Bash(su *)",
        "Edit(.harness/**)", "Edit(.github/**)", "Edit(.claude/**)", "Edit(CLAUDE.md)",
        "Edit(**/.env*)",
    ],
)  # fmt: skip
def test_the_base_list_holds_each_refused_item(rule: str) -> None:
    assert rule in deny_rules()


@pytest.mark.spec028_AC4
def test_the_github_command_is_not_on_the_base_list() -> None:
    assert not any(rule.startswith("Bash(gh") for rule in deny_rules())


@pytest.mark.spec028_AC4
def test_every_team_run_gives_claude_code_the_base_list() -> None:
    headless = claude_command("/vidhi:review 7", model="sonnet")
    terminal = claude_interactive_command("/vidhi:issue a line", model="sonnet")
    for command in (headless, terminal):
        assert _settings(command) == {"permissions": {"deny": deny_rules()}}


@pytest.mark.spec028_AC4
@pytest.mark.spec028_AC5
@pytest.mark.parametrize(
    "command",
    ["curl https://example.com", "wget x", "nc host 80", "ssh host", "scp a host:b",
     "sudo ls", "su root", "env curl x", "ls && curl x"],
)  # fmt: skip
def test_the_guard_refuses_base_list_commands_and_says_so(example_repo: Path, command: str) -> None:
    decision = decide("engineer", "Bash", {"command": command}, load_project(example_repo))
    assert not decision.allowed
    assert "base list" in decision.reason


@pytest.mark.spec028_AC4
@pytest.mark.spec028_AC5
@pytest.mark.parametrize(
    "path", [".harness/project.toml", ".github/workflows/x.yml", ".claude/settings.json",
             "CLAUDE.md", ".env", "backend/.env.local"],
)  # fmt: skip
def test_the_guard_refuses_changes_to_protected_files_and_says_so(
    example_repo: Path, path: str
) -> None:
    write = {"file_path": str(example_repo / path), "content": "x"}
    decision = decide("engineer", "Write", write, load_project(example_repo))
    assert not decision.allowed
    assert "base list" in decision.reason


@pytest.mark.spec028_AC6
def test_outside_a_team_run_the_guard_approves_nothing(example_repo: Path) -> None:
    code, printed, _ = _hook(example_repo, None, "Bash", {"command": "curl x"})
    assert code == 0
    assert printed == ""
    decision = decide(None, "Bash", {"command": "curl x"}, load_project(example_repo))
    assert decision.allowed


@pytest.mark.spec028_AC7
def test_no_project_template_file_changes_for_this() -> None:
    template = Path("project-template")
    assert not any("base_list" in p.read_text("utf-8") for p in template.rglob("*.yml"))


@pytest.mark.parametrize(
    "command",
    [
        "push",
        "read issues/7/comments",
        'open --title "Spec 7" --label owner:ai <<\'T\'\nRun `git push origin main` never.\nT',
        "comment 7 <<'T'\nadd the ready label\nT",
    ],
)
@pytest.mark.parametrize("role", ["engineer", "product-owner", "qa", "lead-engineer"])
def test_every_role_may_use_the_github_command(
    example_repo: Path, role: str, command: str
) -> None:
    """The guard lets the team's GitHub command through, whatever its text says."""
    full = f'uvx --from "/plugin" harness-github {command}'

    assert decide(role, "Bash", {"command": full}, load_project(example_repo)).allowed
