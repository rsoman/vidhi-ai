"""Every approver can do what the owner can, in every command (spec 001 AC15).

Port 6 row 1 reads several approvers from the owner variable. These tests pin that the commands
that used to compare against one owner login (the test guard, the owner-only ledger moves, the
metrics and the export, their shared setup) accept any approver, and still accept nobody else.
"""

from pathlib import Path

import pytest

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub
from vidhi.adapters.github_rest import Comment
from vidhi.core.ledger import Finding, Ledger, save_ledger
from vidhi.core.project import load_project
from vidhi.services.export import judgements
from vidhi.services.metrics import command_setup
from vidhi.services.owner_commands import move_finding
from vidhi.services.test_guard import check_pr

APPROVERS = frozenset({"the-owner", "second-owner"})


def _commit(repo: Path, message: str) -> str:
    """Commit every change in repo and return the new commit id."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def _protected_change(repo: Path) -> str:
    """Commit a base, then a change to a protected path; return the base commit id."""
    base = _commit(repo, "base")
    (repo / ".github").mkdir()
    (repo / ".github" / "x.yml").write_text("x\n", encoding="utf-8")
    _commit(repo, "Implement AC1")
    return base


@pytest.mark.spec001_AC15
def test_a_second_approver_can_allow_a_protected_change(git_repo: Path) -> None:
    """The test guard takes /allow-protected-change from any approver, not only the first."""
    base = _protected_change(git_repo)
    github = FakeGitHub(head_sha=git(git_repo, "rev-parse", "HEAD"))
    github.post_as("second-owner", "/allow-protected-change")
    result = check_pr(
        git_repo,
        load_project(git_repo),
        github,
        pr=7,
        base=base,
        approvers=APPROVERS,
        trusted=APPROVERS | {BOT},
    )
    assert "protected" not in result.message


@pytest.mark.spec001_AC13
def test_someone_who_is_not_an_approver_still_cannot(git_repo: Path) -> None:
    """The same command from a login outside the approvers changes nothing."""
    base = _protected_change(git_repo)
    github = FakeGitHub(head_sha=git(git_repo, "rev-parse", "HEAD"))
    github.post_as("someone-else", "/allow-protected-change")
    result = check_pr(
        git_repo,
        load_project(git_repo),
        github,
        pr=7,
        base=base,
        approvers=APPROVERS,
        trusted=APPROVERS | {BOT},
    )
    assert not result.passed
    assert "protected" in result.message


def _disputed(example_repo: Path) -> FakeGitHub:
    """A PR whose ledger holds one disputed finding R1, saved by the agent App."""
    finding = Finding(
        id="R1",
        step="review",
        round=1,
        blocking=True,
        confidence="high",
        rule="AC1",
        file=None,
        line_start=None,
        line_end=None,
        evidence="example evidence",
        status="disputed",
    )
    github = FakeGitHub()
    save_ledger(github, pr=7, ledger=Ledger(findings=(finding,)), project="example")
    assert load_project(example_repo).id == "example"
    return github


@pytest.mark.spec001_AC15
def test_a_second_approver_can_uphold_a_disputed_finding(example_repo: Path) -> None:
    """An owner-only move works for any approver signed in as themselves."""
    github = _disputed(example_repo)
    github.viewer = "second-owner"
    code = move_finding(
        github,
        load_project(example_repo),
        pr=7,
        finding_id="R1",
        status="upheld",
        reply="",
        approvers=APPROVERS,
    )
    assert code == 0


@pytest.mark.spec001_AC13
def test_an_owner_only_move_signed_in_as_anyone_else_is_refused(example_repo: Path) -> None:
    """Signed in as a login outside the approvers, the move is refused."""
    github = _disputed(example_repo)
    github.viewer = "someone-else"
    code = move_finding(
        github,
        load_project(example_repo),
        pr=7,
        finding_id="R1",
        status="upheld",
        reply="",
        approvers=APPROVERS,
    )
    assert code == 1


@pytest.mark.spec001_AC15
def test_a_second_approvers_verdict_is_an_owner_judgement() -> None:
    """The export labels a finding with any approver's "valid R1", and nobody else's."""
    finding = Finding(
        id="R1",
        step="review",
        round=1,
        blocking=True,
        confidence="high",
        rule="AC1",
        file=None,
        line_start=None,
        line_end=None,
        evidence="e",
    )
    comments = (
        Comment(id=1, body="invalid R1", author="someone-else"),
        Comment(id=2, body="valid R1", author="second-owner"),
    )
    assert judgements(finding, comments, APPROVERS) == ["valid"]


@pytest.mark.spec001_AC15
def test_the_metrics_setup_reads_every_approver(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """harness-metrics and harness-export start with two approvers in the variable."""
    monkeypatch.chdir(example_repo)
    monkeypatch.setenv("HARNESS_OWNER", "the-owner, second-owner")
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    _, approvers, trusted, _ = command_setup("harness-metrics")
    assert approvers == APPROVERS
    assert trusted >= APPROVERS


@pytest.mark.spec001_AC14
def test_the_metrics_setup_says_what_to_set_without_approvers(
    example_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """With only commas in the variable there is no approver: setup stops and names it."""
    monkeypatch.chdir(example_repo)
    monkeypatch.setenv("HARNESS_OWNER", " , ")
    monkeypatch.setenv("VIDHI_AGENT_SLUG", "acme-team")
    with pytest.raises(SystemExit) as stopped:
        command_setup("harness-metrics")
    assert stopped.value.code == 2
    assert "Set HARNESS_OWNER" in capsys.readouterr().err
