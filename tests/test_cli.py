"""Unit tests for the command-line entry points and their helpers (no network)."""

import io
import json
from pathlib import Path

import pytest

from tests.conftest import git, write_reports
from tests.fakes import FakeGitHub
from vidhi.cli import ledger as ledgercli
from vidhi.cli import step
from vidhi.cli import test_guard as testguard
from vidhi.config.env import trusted_accounts
from vidhi.config.wiring import MissingTokenError, client_for
from vidhi.core.context import PrContext
from vidhi.core.ledger import Finding, Ledger, save_ledger
from vidhi.core.project import load_project
from vidhi.services.owner_commands import (
    FindingMove,
    add_findings,
    changed_since,
    load_ledger,
    move_finding,
)


def _bug(finding_id: str = "Q1") -> Finding:
    return Finding(
        id=finding_id,
        step="qa",
        round=1,
        blocking=True,
        confidence="high",
        rule="AC3",
        file="pkg/app.py",
        line_start=1,
        line_end=1,
        evidence="wrong value",
        bug=True,
        repro="import app; app.VALUE",
    )


def _commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def test_resolving_a_bug_needs_fix_and_test(example_repo: Path) -> None:
    github = FakeGitHub()
    save_ledger(github, pr=7, ledger=Ledger().add(_bug()).move("Q1", "accepted"), project="example")
    code = move_finding(
        PrContext(load_project(example_repo), github, frozenset(), frozenset()),
        FindingMove("Q1", "resolved", ""),
        pr=7,
    ).code
    assert code == 1
    assert load_ledger(github, load_project(example_repo), 7).get("Q1").status == "accepted"


def test_resolving_a_bug_runs_the_regression_check(git_repo: Path) -> None:
    write_reports(git_repo)
    (git_repo / "pkg").mkdir()
    (git_repo / "pkg" / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    _commit(git_repo, "Implement AC1")
    (git_repo / "pkg" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    (git_repo / "pkg" / "check_value.py").write_text(
        "from app import VALUE\nassert VALUE == 2\n", encoding="utf-8"
    )
    fix = _commit(git_repo, "Fix Q1")
    github = FakeGitHub()
    project = load_project(git_repo)
    save_ledger(github, pr=7, ledger=Ledger().add(_bug()).move("Q1", "accepted"), project="example")
    code = move_finding(
        PrContext(project, github, frozenset(), frozenset()),
        FindingMove("Q1", "resolved", "fixed", fix_sha=fix, test_path="pkg/check_value.py"),
        pr=7,
        repo=git_repo,
    ).code
    assert code == 0
    assert load_ledger(github, project, 7).get("Q1").status == "resolved"


def test_bad_findings_json_changes_nothing(example_repo: Path) -> None:
    github = FakeGitHub()
    code = add_findings(
        PrContext(load_project(example_repo), github, frozenset(), frozenset()),
        pr=7,
        findings_json="{not json",
        changed={},
    ).code
    assert code == 1
    assert github.stored == []


def test_changed_lines_are_read_from_the_diff(git_repo: Path) -> None:
    (git_repo / "app.py").write_text("a\nb\nc\nd\n", encoding="utf-8")
    base = _commit(git_repo, "Implement AC1")
    (git_repo / "app.py").write_text("a\nB\nC\nd\ne\n", encoding="utf-8")
    _commit(git_repo, "Fix R1")
    assert changed_since(git_repo, base) == {"app.py": [(2, 3), (5, 5)]}
    assert changed_since(git_repo, None) == {}


def test_ledger_show_prints_the_findings(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    github = FakeGitHub()
    save_ledger(github, pr=7, ledger=Ledger().add(_bug()), project="example")
    monkeypatch.chdir(example_repo)
    monkeypatch.setattr(ledgercli, "client_for", lambda project: github)
    monkeypatch.setattr("sys.argv", ["harness-ledger", "show", "7"])
    with pytest.raises(SystemExit) as exit_info:
        ledgercli.main()
    assert exit_info.value.code == 0
    assert json.loads(capsys.readouterr().out)[0]["id"] == "Q1"


def test_ledger_add_reads_findings_from_stdin(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    github = FakeGitHub()
    finding = {
        "id": "R1",
        "step": "review",
        "round": 1,
        "blocking": True,
        "confidence": "high",
        "rule": "AC3",
        "file": None,
        "line_start": None,
        "line_end": None,
        "evidence": "x",
    }
    monkeypatch.chdir(example_repo)
    monkeypatch.setattr(ledgercli, "client_for", lambda project: github)
    monkeypatch.setattr("sys.argv", ["harness-ledger", "add", "7"])
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps([finding])))
    with pytest.raises(SystemExit) as exit_info:
        ledgercli.main()
    assert exit_info.value.code == 0
    assert load_ledger(github, load_project(example_repo), 7).get("R1").blocking


def test_step_needs_a_token(example_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)  # the agent's name for its token also counts
    with pytest.raises(MissingTokenError, match="Set GITHUB_TOKEN or GH_TOKEN"):
        client_for(load_project(example_repo))


def test_step_usage_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["harness-step", "review"])
    with pytest.raises(SystemExit) as exit_info:
        step.main()
    assert exit_info.value.code == 2


def test_owner_login_comes_from_the_named_variable(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HARNESS_OWNER", "the-owner")
    monkeypatch.delenv("VIDHI_AGENT_SLUG", raising=False)
    assert trusted_accounts(load_project(example_repo)) == frozenset(
        {"github-actions[bot]", "the-owner"}
    )


def test_the_agent_app_login_comes_from_its_slug_not_a_fixed_name(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each project installs its own agent App under any name (owner review of PR 6)."""
    monkeypatch.setenv("HARNESS_OWNER", "the-owner")
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    trusted = trusted_accounts(load_project(example_repo))
    assert trusted == frozenset({"acme-team[bot]", "github-actions[bot]", "the-owner"})
    assert "claude[bot]" not in trusted


@pytest.mark.parametrize("slug", ["acme team", "acme[bot]", "Acme", "-acme"])
def test_an_agent_slug_github_could_not_have_issued_is_refused(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch, slug: str
) -> None:
    monkeypatch.setenv("VIDHI_AGENT_SLUG", slug)
    with pytest.raises(ValueError, match="VIDHI_AGENT_SLUG"):
        trusted_accounts(load_project(example_repo))


def test_test_guard_cli_with_a_freeze_point(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (git_repo / "backend" / "tests").mkdir(parents=True)
    (git_repo / "backend" / "tests" / "test_a.py").write_text("x = 1\n", encoding="utf-8")
    freeze = _commit(git_repo, "Red: a")
    monkeypatch.chdir(git_repo)
    monkeypatch.setattr("sys.argv", ["harness-test-guard", "--freeze", freeze])
    with pytest.raises(SystemExit) as exit_info:
        testguard.main()
    assert exit_info.value.code == 0
    assert "No frozen test changed" in capsys.readouterr().out
