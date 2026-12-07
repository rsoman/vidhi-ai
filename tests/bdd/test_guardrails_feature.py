"""Step definitions for features/guardrails.feature (spec 002 AC29)."""

import tempfile
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from vidhi.guard import Decision, decide
from vidhi.project import Project, load_project

scenarios("guardrails.feature")


@pytest.fixture
def context() -> dict[str, object]:
    return {}


@given("the example project settings", target_fixture="project")
def example_project(example_repo: Path) -> Project:
    return load_project(example_repo)


@given(parsers.parse('the role "{role}"'), target_fixture="role")
def a_role(role: str) -> str | None:
    return role


@given("no role", target_fixture="role")
def no_role() -> str | None:
    return None


def _write(project: Project, role: str | None, path: str) -> Decision:
    target = path if path.startswith("/") else str(project.root / path)
    return decide(role, "Write", {"file_path": target, "content": "x"}, project)


@when(parsers.parse('it writes "{path}" as an absolute path'), target_fixture="decision")
def writes_absolute(project: Project, role: str | None, path: str) -> Decision:
    return _write(project, role, path)


@when(parsers.parse('it writes "{path}"'), target_fixture="decision")
def writes(project: Project, role: str | None, path: str) -> Decision:
    return _write(project, role, path)


@when("it writes a file in the system temp folder", target_fixture="decision")
def writes_temp(project: Project, role: str | None) -> Decision:
    return _write(project, role, str(Path(tempfile.gettempdir()) / "probe.py"))


@when(parsers.parse('it reads "{path}"'), target_fixture="decision")
def reads(project: Project, role: str | None, path: str) -> Decision:
    return decide(role, "Read", {"file_path": str(project.root / path)}, project)


@when(parsers.parse('it runs the command "{command}"'), target_fixture="decision")
def runs(project: Project, role: str | None, command: str) -> Decision:
    return decide(role, "Bash", {"command": command}, project)


@then("the write is blocked")
@then("the action is blocked")
def blocked(decision: Decision) -> None:
    assert not decision.allowed


@then("the write is allowed")
@then("the action is allowed")
def allowed(decision: Decision) -> None:
    assert decision.allowed, decision.reason


@then(parsers.parse('the reason mentions "{text}"'))
def reason_mentions(decision: Decision, text: str) -> None:
    assert text in decision.reason
