"""One shared way of preparing a Claude run, for a step and for the terminal interview."""

import ast
from contextlib import AbstractContextManager
from pathlib import Path

import pytest

from tests.conftest import REAL_SIGN_CHECK, write_settings
from vidhi.core.claude_sign_in import API_KEY, ON_SUBSCRIPTION, SignIn
from vidhi.core.constants import GUARD_SIGN_VARIABLE
from vidhi.core.project import load_project
from vidhi.services import guard_sign, plugin_check
from vidhi.services.prepared_run import PreparedRun, prepared_run

SERVICES = Path(__file__).resolve().parents[1] / "src" / "vidhi" / "services"
SOURCE = {"PATH": "/usr/bin", "CLAUDE_CODE_OAUTH_TOKEN": "claude-token"}


def _prepare(root: Path, signed: SignIn = ON_SUBSCRIPTION) -> AbstractContextManager[PreparedRun]:
    """Prepare a review run in a project made in root."""
    write_settings(root)
    return prepared_run(
        load_project(root), SOURCE, step="review", model="opus", plugin_dir=None, signed=signed
    )


def test_a_prepared_run_has_the_locked_down_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Every other test pretends the guard was called; this one looks for real.
    monkeypatch.setattr(guard_sign, "was_called", REAL_SIGN_CHECK)
    with _prepare(tmp_path) as run:
        assert run.problem == ""
        assert run.env["HARNESS_ROLE"] == "lead-engineer"
        assert run.env["CLAUDE_CODE_OAUTH_TOKEN"] == SOURCE["CLAUDE_CODE_OAUTH_TOKEN"]
        assert not run.guard_called()
        Path(run.env[GUARD_SIGN_VARIABLE]).write_text("", encoding="utf-8")
        assert run.guard_called()


def test_a_plugin_that_does_not_load_is_a_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(plugin_check, "PREFLIGHT", lambda command, env: "")
    with _prepare(tmp_path) as run:
        assert "did not start" in run.problem


def test_the_run_folders_are_removed_when_claude_fails(tmp_path: Path) -> None:
    home = Path()
    with pytest.raises(RuntimeError), _prepare(tmp_path) as run:
        home = Path(run.env["HOME"])
        raise RuntimeError("Claude failed")
    assert home.name == "home" and not home.exists()


def test_a_key_run_is_said_to_be_billed(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with _prepare(tmp_path, SignIn(API_KEY)):
        assert API_KEY.billed in caplog.text


# The modules that may build run settings themselves: the shared preparation, the one it uses, and
# two that start no team run (asking who is signed in, and running the new tests).
MAY_BUILD_SETTINGS = {"prepared_run", "team_env", "sign_in", "red_check"}


def test_no_flow_builds_its_own_run_settings() -> None:
    builders = []
    for path in SERVICES.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = {
            name.name.rsplit(".", 1)[-1]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom | ast.Import)
            for name in node.names
        }
        if imported & {"team_env", "minimal_env"}:
            builders.append(path.stem)
    assert set(builders) <= MAY_BUILD_SETTINGS
