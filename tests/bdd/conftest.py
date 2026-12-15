"""Steps shared between features.

Guard steps, shared by the guardrails, floor and no-merge features (spec 002 AC24, AC29; spec 001
AC12), moved here unchanged from test_guardrails_feature.py. The metrics source steps, shared by
the metrics and export features (spec 002 AC32 to AC35, AC45), live in source_steps.py and are
imported below, which registers them for every feature in this folder.
"""

import tempfile
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, then, when

from tests.bdd.source_steps import *  # noqa: F403 (registers the shared metrics source steps)
from vidhi.core.guard import Decision, decide
from vidhi.core.project import Project, load_project


@pytest.fixture
def context() -> dict[str, object]:
    """Values a guard scenario's steps share."""
    return {}


@given("the example project settings", target_fixture="project")
def example_project(example_repo: Path) -> Project:
    """The example project's settings, read from a fresh folder."""
    return load_project(example_repo)


@given(parsers.parse('the role "{role}"'), target_fixture="role")
def a_role(role: str) -> str | None:
    """The role the agent acts in."""
    return role


@given("no role", target_fixture="role")
def no_role() -> str | None:
    """No role: the person's own session."""
    return None


def _write(project: Project, role: str | None, path: str) -> Decision:
    """Ask the guard about writing path (relative to the project unless absolute) in this role."""
    target = path if path.startswith("/") else str(project.root / path)
    return decide(role, "Write", {"file_path": target, "content": "x"}, project)


@when(parsers.parse('it writes "{path}" as an absolute path'), target_fixture="decision")
def writes_absolute(project: Project, role: str | None, path: str) -> Decision:
    """The guard's answer to a write given as an absolute path."""
    return _write(project, role, path)


@when(parsers.parse('it writes "{path}"'), target_fixture="decision")
def writes(project: Project, role: str | None, path: str) -> Decision:
    """The guard's answer to a write inside the project."""
    return _write(project, role, path)


@when("it writes a file in the system temp folder", target_fixture="decision")
def writes_temp(project: Project, role: str | None) -> Decision:
    """The guard's answer to a write in the system temp folder, outside the project."""
    return _write(project, role, str(Path(tempfile.gettempdir()) / "probe.py"))


@when(parsers.parse('it reads "{path}"'), target_fixture="decision")
def reads(project: Project, role: str | None, path: str) -> Decision:
    """The guard's answer to reading a project file."""
    return decide(role, "Read", {"file_path": str(project.root / path)}, project)


@when(parsers.parse('it runs the command "{command}"'), target_fixture="decision")
def runs(project: Project, role: str | None, command: str) -> Decision:
    """The guard's answer to a shell command."""
    return decide(role, "Bash", {"command": command}, project)


@then("the write is blocked")
@then("the action is blocked")
def blocked(decision: Decision) -> None:
    """The guard said no."""
    assert not decision.allowed


@then("the write is allowed")
@then("the action is allowed")
def allowed(decision: Decision) -> None:
    """The guard said yes; its reason shows if not."""
    assert decision.allowed, decision.reason


@then(parsers.parse('the reason mentions "{text}"'))
def reason_mentions(decision: Decision, text: str) -> None:
    """The guard's reason names this text."""
    assert text in decision.reason
