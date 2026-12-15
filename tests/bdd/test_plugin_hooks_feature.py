"""Step definitions for features/plugin_hooks.feature (spec 001 AC9, AC29; ADR 0001 section 2).

Each step drives vidhi.cli.hook.run_event with in-memory streams, a temp project and a temp generic
rules folder, so no environment variable has to be set or restored.
"""

import io
import json
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from vidhi.cli.hook import run_event

scenarios("plugin_hooks.feature")


@pytest.fixture
def stdout() -> io.StringIO:
    """What the hook prints: for SessionStart, the context Claude Code adds to the session."""
    return io.StringIO()


@pytest.fixture
def stderr() -> io.StringIO:
    """The hook's message when it blocks."""
    return io.StringIO()


@pytest.fixture
def rules_dir(tmp_path: Path) -> Path:
    """A generic rules folder outside the project; steps fill it."""
    folder = tmp_path / "plugin-rules"
    folder.mkdir()
    return folder


class FakeLauncher:
    """Stands in for launcher.ensure_launcher: counts calls and can fail with a message."""

    def __init__(self) -> None:
        """No calls yet, and no failure."""
        self.calls = 0
        self.error: str | None = None

    def __call__(self) -> str | None:
        """Record the call; return the failure message, or None when the launcher is ready."""
        self.calls += 1
        return self.error


@pytest.fixture
def launcher() -> FakeLauncher:
    """A launcher install that succeeds unless a step says otherwise."""
    return FakeLauncher()


@given(parsers.parse('the launcher install fails with "{message}"'))
def launcher_fails(launcher: FakeLauncher, message: str) -> None:
    """The install step fails, as with no network."""
    launcher.error = message


@given("a repository with the example project settings", target_fixture="root")
def repo_with_settings(example_repo: Path) -> Path:
    """The example project from conftest."""
    return example_repo


@given("no role", target_fixture="role")
def no_role() -> None:
    """A person's own session: HARNESS_ROLE is unset."""
    return None


@given(parsers.parse('the role "{role}"'), target_fixture="role")
def a_role(role: str) -> str:
    """A team run: harness-step set HARNESS_ROLE."""
    return role


@given(parsers.parse('the generic always-on rules say "{text}"'))
def generic_always_on(rules_dir: Path, text: str) -> None:
    """The plugin's rules/always-on.md."""
    (rules_dir / "always-on.md").write_text(text + "\n", encoding="utf-8")


@given(parsers.parse('the project\'s always-on extra says "{text}"'))
def project_always_on_extra(root: Path, text: str) -> None:
    """The project's .harness/rules/always-on.extra.md, added after the generic rule."""
    folder = root / ".harness" / "rules"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "always-on.extra.md").write_text(text + "\n", encoding="utf-8")


@given("no generic rules folder", target_fixture="rules_dir")
def no_rules_folder(tmp_path: Path) -> Path:
    """A rules folder that does not exist, as when the plugin root is wrong."""
    return tmp_path / "missing"


def _run(payload: str, root: Path, role: str | None, rules_dir: Path, out: io.StringIO,
         err: io.StringIO, launcher: FakeLauncher | None = None) -> int:  # fmt: skip
    """Run one hook event with these inputs and return its exit code."""
    return run_event(
        io.StringIO(payload),
        out,
        err,
        role=role,
        project_dir=root,
        rules_dir=rules_dir,
        ensure_launcher=launcher or FakeLauncher(),
    )


@when(
    parsers.parse('the hook receives the command "{name}" with "{args}"'),
    target_fixture="exit_code",
)
def receives_command(
    root: Path,
    role: str | None,
    rules_dir: Path,
    stdout: io.StringIO,
    stderr: io.StringIO,
    name: str,
    args: str,
) -> int:
    """A UserPromptExpansion event, shaped as Claude Code sends it for a plugin skill."""
    payload = {
        "hook_event_name": "UserPromptExpansion",
        "expansion_type": "slash_command",
        "command_name": name,
        "command_args": args,
        "command_source": "plugin",
        "prompt": f"/{name} {args}",
    }
    return _run(json.dumps(payload), root, role, rules_dir, stdout, stderr)


@when(parsers.parse('the hook receives "{raw}"'), target_fixture="exit_code")
def receives_raw(
    root: Path,
    role: str | None,
    rules_dir: Path,
    stdout: io.StringIO,
    stderr: io.StringIO,
    raw: str,
) -> int:
    """Input that is not a JSON event at all."""
    return _run(raw, root, role, rules_dir, stdout, stderr)


@when("a session starts", target_fixture="exit_code")
def session_starts(
    root: Path,
    role: str | None,
    rules_dir: Path,
    stdout: io.StringIO,
    stderr: io.StringIO,
    launcher: FakeLauncher,
) -> int:
    """A SessionStart event, as Claude Code sends it on startup."""
    payload = {"hook_event_name": "SessionStart", "source": "startup"}
    return _run(json.dumps(payload), root, role, rules_dir, stdout, stderr, launcher)


@then(parsers.parse("the hook exits with code {code:d}"))
def exits_with(exit_code: int, code: int) -> None:
    """0 lets the event go ahead, 2 blocks it."""
    assert exit_code == code


@then(parsers.parse('the hook message mentions "{text}"'))
def message_mentions(stderr: io.StringIO, text: str) -> None:
    """The reason the person or agent sees."""
    assert text in stderr.getvalue()


@then(parsers.parse('the session context contains "{text}"'))
def context_contains(stdout: io.StringIO, text: str) -> None:
    """The text Claude Code adds to the session's context."""
    assert text in stdout.getvalue()


@then("the session context is empty")
def context_empty(stdout: io.StringIO) -> None:
    """Nothing is added to a person's own session."""
    assert stdout.getvalue() == ""


@then("the launcher was checked")
def launcher_checked(launcher: FakeLauncher) -> None:
    """The session start asked for the launcher once."""
    assert launcher.calls == 1
