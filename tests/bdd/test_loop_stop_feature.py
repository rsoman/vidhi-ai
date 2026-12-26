"""Step definitions for features/loop_stop.feature (spec 002 AC20, AC21)."""

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from tests.conftest import git, write_reports
from vidhi.core.ledger import Finding, Ledger, LedgerError
from vidhi.core.project import load_project
from vidhi.services.fix_loop import CheckResult, check_regression, find_reverts, matches_resolved

scenarios("loop_stop.feature")

CHECK = "from app import VALUE\nassert VALUE == 2, VALUE\n"


def _commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def state() -> dict[str, object]:
    return {}


def _repo_with_fix(repo: Path, old_value: int) -> str:
    write_reports(repo)
    (repo / "pkg").mkdir()
    (repo / "pkg" / "app.py").write_text(f"VALUE = {old_value}\n", encoding="utf-8")
    _commit(repo, "Implement AC1")
    (repo / "pkg" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    (repo / "pkg" / "check_value.py").write_text(CHECK, encoding="utf-8")
    return _commit(repo, "Fix Q1")


@given(
    "a repository where a fix commit adds a test that fails on the commit before",
    target_fixture="repo",
)
def fix_with_failing_test(git_repo: Path, state: dict[str, object]) -> Path:
    state["fix"] = _repo_with_fix(git_repo, old_value=1)
    return git_repo


@given(
    "a repository where a fix commit adds a test that also passes on the commit before",
    target_fixture="repo",
)
def fix_with_passing_test(git_repo: Path, state: dict[str, object]) -> Path:
    state["fix"] = _repo_with_fix(git_repo, old_value=2)
    return git_repo


@when("the harness checks the regression test for the fix", target_fixture="result")
def check_fix(repo: Path, state: dict[str, object]) -> CheckResult:
    fix = state["fix"]
    assert isinstance(fix, str)
    return check_regression(repo, load_project(repo), fix_sha=fix, test_path="pkg/check_value.py")


@when(
    parsers.parse('the harness checks the regression test "{test_path}" for the fix'),
    target_fixture="result",
)
def check_fix_path(repo: Path, state: dict[str, object], test_path: str) -> CheckResult:
    fix = state["fix"]
    assert isinstance(fix, str)
    return check_regression(repo, load_project(repo), fix_sha=fix, test_path=test_path)


@then("the regression check passes")
def regression_passes(result: CheckResult) -> None:
    assert result.passed, result.message


@then(parsers.parse('the regression check fails with a message mentioning "{text}"'))
def regression_fails(result: CheckResult, text: str) -> None:
    assert not result.passed
    assert text in result.message


@given(parsers.parse('a ledger with an accepted bug finding "{finding_id}"'))
def accepted_bug(state: dict[str, object], finding_id: str) -> None:
    bug = Finding(
        id=finding_id,
        step="qa",
        round=1,
        blocking=True,
        confidence="high",
        rule="AC3",
        file="app.py",
        line_start=1,
        line_end=1,
        evidence="crash",
        bug=True,
        repro="call f('')",
    )
    state["ledger"] = Ledger().add(bug).move(finding_id, "accepted")


@when(parsers.parse('"{finding_id}" is moved to "resolved" without a regression check'))
def resolve_without_check(state: dict[str, object], finding_id: str) -> None:
    ledger = state["ledger"]
    assert isinstance(ledger, Ledger)
    try:
        ledger.move(finding_id, "resolved")
    except LedgerError as error:
        state["error"] = str(error)


@then(parsers.parse('the change is refused with a message mentioning "{text}"'))
def refused(state: dict[str, object], text: str) -> None:
    assert text in str(state.get("error", ""))


@given(
    parsers.parse('a repository with a first fix that adds the line "{line}"'),
    target_fixture="repo",
)
def first_fix(git_repo: Path, state: dict[str, object], line: str) -> Path:
    (git_repo / "app.py").write_text("def f():\n    pass\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    (git_repo / "app.py").write_text(f"def f():\n    {line}\n", encoding="utf-8")
    state["fixes"] = [_commit(git_repo, "Fix R1")]
    state["first_line"] = line
    return git_repo


@given(parsers.parse('a second fix that removes the line "{line}"'))
def second_fix_removes(repo: Path, state: dict[str, object], line: str) -> None:
    (repo / "app.py").write_text("def f():\n    pass\n", encoding="utf-8")
    fixes = state["fixes"]
    assert isinstance(fixes, list)
    fixes.append(_commit(repo, "Fix R2"))  # pyright: ignore[reportUnknownMemberType]


@given(parsers.parse('a second fix that adds the line "{line}"'))
def second_fix_adds(repo: Path, state: dict[str, object], line: str) -> None:
    first = state["first_line"]
    (repo / "app.py").write_text(f"def f():\n    {first}\n    {line}\n", encoding="utf-8")
    fixes = state["fixes"]
    assert isinstance(fixes, list)
    fixes.append(_commit(repo, "Fix R2"))  # pyright: ignore[reportUnknownMemberType]


@when("the harness checks the fixes for oscillation")
def check_oscillation(repo: Path, state: dict[str, object]) -> None:
    fixes = state["fixes"]
    assert isinstance(fixes, list)
    state["stop"] = find_reverts(repo, [str(sha) for sha in fixes])  # pyright: ignore[reportUnknownVariableType]


@given(
    parsers.parse(
        'a ledger where "{finding_id}" citing "{rule}" on "{file}" lines {start:d} to {end:d}'
        " is resolved"
    )
)
def resolved_finding(
    state: dict[str, object], finding_id: str, rule: str, file: str, start: int, end: int
) -> None:
    old = Finding(
        id=finding_id,
        step="review",
        round=1,
        blocking=True,
        confidence="high",
        rule=rule,
        file=file,
        line_start=start,
        line_end=end,
        evidence="example",
    )
    state["ledger"] = Ledger().add(old).move(finding_id, "accepted").move(finding_id, "resolved")


@when(parsers.parse('a new finding citing "{rule}" on "{file}" line {line:d} is checked'))
def new_finding_checked(state: dict[str, object], rule: str, file: str, line: int) -> None:
    ledger = state["ledger"]
    assert isinstance(ledger, Ledger)
    new = Finding(
        id="R5",
        step="review",
        round=2,
        blocking=True,
        confidence="high",
        rule=rule,
        file=file,
        line_start=line,
        line_end=line,
        evidence="example",
    )
    state["stop"] = matches_resolved(ledger, new)


@then(parsers.parse('the loop stops with a message mentioning "{text}"'))
def loop_stops(state: dict[str, object], text: str) -> None:
    stop = state["stop"]
    assert isinstance(stop, str)
    assert text in stop


@then("the loop does not stop")
def loop_continues(state: dict[str, object]) -> None:
    assert state["stop"] is None
