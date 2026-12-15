"""Step definitions for features/hook.feature (spec 002 AC29, AC35)."""

import io
import json
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from vidhi.cli.hook import run_hook

scenarios("hook.feature")


@given("a repository with the example project settings", target_fixture="root")
def repo_with_settings(example_repo: Path) -> Path:
    return example_repo


@given("a repository without project settings", target_fixture="root")
def repo_without_settings(tmp_path: Path) -> Path:
    return tmp_path


@given(parsers.parse('the role "{role}"'), target_fixture="role")
def a_role(role: str) -> str:
    return role


@pytest.fixture
def stderr() -> io.StringIO:
    return io.StringIO()


@when(parsers.parse('the hook receives "{raw}"'), target_fixture="exit_code")
def hook_receives_raw(root: Path, role: str, raw: str, stderr: io.StringIO) -> int:
    return run_hook(io.StringIO(raw), stderr, role=role, project_dir=root)


@when(parsers.parse('the hook receives a write to "{path}"'), target_fixture="exit_code")
def hook_receives_write(root: Path, role: str, path: str, stderr: io.StringIO) -> int:
    payload = {"tool_name": "Write", "tool_input": {"file_path": str(root / path)}}
    return run_hook(io.StringIO(json.dumps(payload)), stderr, role=role, project_dir=root)


@then(parsers.parse("the hook exits with code {code:d}"))
def exits_with(exit_code: int, code: int) -> None:
    assert exit_code == code


@then(parsers.parse('the hook message mentions "{text}"'))
def message_mentions(stderr: io.StringIO, text: str) -> None:
    assert text in stderr.getvalue()
