"""The workflows pass the approvers as HARNESS_OWNER; a project may name another variable."""

import importlib
from pathlib import Path

import pytest

from vidhi.core.ac_coverage import CoverageResult
from vidhi.core.outcome import Outcome
from vidhi.services.test_guard import GuardResult

# Command module, the service call it ends in, what that call returns, and the arguments.
COMMANDS = [
    ("metrics", "run_metrics", Outcome(), []),
    ("export", "run_export", Outcome(), []),
    ("walkthrough", "check_walkthrough", Outcome(), ["--pr", "7"]),
    ("ac_coverage", "check_pr", CoverageResult(True, "ok"), ["--pr", "7", "--base", "abc"]),
    ("test_guard", "check_pr", GuardResult(True, "ok"), ["--pr", "7", "--base", "abc"]),
]


@pytest.mark.parametrize(("command", "service", "result", "arguments"), COMMANDS)
def test_a_command_on_github_finds_the_approvers_under_the_projects_own_variable(
    example_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    command: str,
    service: str,
    result: object,
    arguments: list[str],
) -> None:
    """Each command a workflow starts reads the approvers even when the variable is renamed."""
    settings = example_repo / ".harness" / "project.toml"
    text = settings.read_text("utf-8").replace('"HARNESS_OWNER"', '"SHOP_OWNER"')
    settings.write_text(text, encoding="utf-8")
    monkeypatch.chdir(example_repo)
    # Set then removed, so that whatever the command sets is cleared after the test.
    monkeypatch.setenv("SHOP_OWNER", "")
    monkeypatch.delenv("SHOP_OWNER")
    monkeypatch.setenv("HARNESS_OWNER", "the-owner")
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    module = importlib.import_module(f"vidhi.cli.{command}")
    seen: list[object] = []

    def capture(*args: object, **kwargs: object) -> object:
        seen.extend([*args, *kwargs.values()])
        return result

    monkeypatch.setattr(module, service, capture)
    monkeypatch.setattr("sys.argv", [f"harness-{command}", *arguments])
    with pytest.raises(SystemExit) as stopped:
        module.main()

    assert stopped.value.code == 0
    assert any("the-owner" in str(value) for value in seen)
