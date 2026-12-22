"""Flagging exclusions added or changed since the spec was approved (spec 016, plan 016).

Each test builds a git repository whose base commit holds the approved spec, then commits a PR on
top that changes the spec (or adds it) and tags scenarios, as a code PR would.
"""

import json
from pathlib import Path

import pytest

from tests.conftest import git
from tests.fakes import BOT, FakeGitHub, approve_plan
from vidhi.core.ac_coverage import CoverageResult
from vidhi.core.context import PrContext
from vidhi.core.project import Project, load_project
from vidhi.services import ac_coverage
from vidhi.services.run_step import ClaudeRun, run_step

SPEC = "specs/007-demo.md"
FEATURES = "backend/tests/features"
TRUSTED = frozenset({BOT, "the-owner"})
APPROVERS = frozenset({"the-owner"})
# The spec as the owner approved it: three criteria, all needing a scenario.
APPROVED = """# 007: Demo

## Acceptance criteria

- **AC1** A learner sees their streak.
- **AC2** A learner with no lessons sees an empty streak.
- **AC3** The guide explains streaks.
"""
# The same spec with AC3 left out of the scenario check, with a reason.
EXCLUDED = APPROVED.replace(
    "The guide explains streaks.",
    "The guide explains streaks. Not testable by a scenario: checked in the guide review.",
)
# Scenarios covering AC1 and AC2 only.
SCENARIOS = """@spec-007
Feature: Streaks

  @AC1
  Scenario: Shown
    Given a learner

  @AC2
  Scenario: Empty
    Given a learner with no lessons
"""


def _write(repo: Path, path: str, body: str) -> None:
    """Write one file under repo, creating its folders."""
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")


def _commit(repo: Path, message: str) -> str:
    """Commit everything with this message and return the commit's id."""
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def _pr(repo: Path, *, approved: str | None, spec: str) -> str:
    """Commit the approved spec (when there is one) as the base, then the PR's spec and scenarios.

    Returns the base commit's id.
    """
    if approved is not None:
        _write(repo, SPEC, approved)
    base = _commit(repo, "base")
    _write(repo, SPEC, spec)
    _write(repo, f"{FEATURES}/streak.feature", SCENARIOS)
    _commit(repo, "Scenarios: spec 007")
    return base


def _check(repo: Path, base: str) -> CoverageResult:
    """The check for the PR from base to HEAD."""
    return ac_coverage.check_pr_files(repo, load_project(repo), base=base, head="HEAD")


def _row(result: CoverageResult, criterion: str) -> str:
    """The coverage list's row for one criterion, or "" when it has none."""
    return next((r for r in result.message.splitlines() if r.startswith(f"| {criterion} |")), "")


@pytest.mark.spec016_AC1
def test_exclusion_new_in_the_pr_is_flagged_with_its_reason(git_repo: Path) -> None:
    """The approved spec needed a scenario for AC3; the PR excludes it."""
    base = _pr(git_repo, approved=APPROVED, spec=EXCLUDED)
    result = _check(git_repo, base)
    assert result.passed is True, result.message
    row = _row(result, "AC3")
    assert "new in this PR" in row and "checked in the guide review." in row


@pytest.mark.spec016_AC1
def test_criterion_added_by_the_pr_and_excluded_is_flagged(git_repo: Path) -> None:
    """A criterion the approved spec did not have, added already excluded, counts as new."""
    extra = EXCLUDED + "- **AC4** Wording. Not testable by a scenario: checked in review.\n"
    base = _pr(git_repo, approved=APPROVED, spec=extra)
    assert "new in this PR" in _row(_check(git_repo, base), "AC4")


@pytest.mark.spec016_AC2
def test_changed_reason_is_flagged_with_the_old_and_the_new_reason(git_repo: Path) -> None:
    """The base excluded AC3 for one reason; the PR gives another."""
    changed = EXCLUDED.replace("checked in the guide review.", "no one can test a guide.")
    base = _pr(git_repo, approved=EXCLUDED, spec=changed)
    row = _row(_check(git_repo, base), "AC3")
    assert "changed in this PR" in row
    assert "checked in the guide review." in row and "no one can test a guide." in row


@pytest.mark.spec016_AC3
def test_unchanged_exclusion_has_no_flag(git_repo: Path) -> None:
    """The same exclusion at the base and in the PR is listed as before. The PR still changes the
    spec elsewhere (a new section), because a PR that leaves the spec alone delivers no spec."""
    base = _pr(git_repo, approved=EXCLUDED, spec=EXCLUDED + "\n## Decisions\n\nNone.\n")
    row = _row(_check(git_repo, base), "AC3")
    assert row == "| AC3 | excluded: checked in the guide review. |"


@pytest.mark.spec016_AC4
def test_spec_added_by_the_pr_has_no_flag(git_repo: Path) -> None:
    """The spec is not at the base: the owner is approving it in this PR."""
    base = _pr(git_repo, approved=None, spec=EXCLUDED)
    result = _check(git_repo, base)
    assert result.passed is True, result.message
    assert _row(result, "AC3") == "| AC3 | excluded: checked in the guide review. |"
    assert "this PR" not in result.message


@pytest.mark.spec016_AC5
def test_wording_in_the_reason_cannot_remove_the_flag(git_repo: Path) -> None:
    """A reason that claims the exclusion was approved earlier is still flagged."""
    claim = APPROVED.replace(
        "The guide explains streaks.",
        "The guide explains streaks. Not testable by a scenario: already approved earlier.",
    )
    base = _pr(git_repo, approved=APPROVED, spec=claim)
    assert "new in this PR" in _row(_check(git_repo, base), "AC3")


@pytest.mark.spec016_AC6
def test_a_flag_does_not_fail_the_check(git_repo: Path) -> None:
    """Flagged and fully covered: the check passes."""
    base = _pr(git_repo, approved=APPROVED, spec=EXCLUDED)
    assert _check(git_repo, base).passed is True


@pytest.mark.spec016_AC6
def test_a_gap_still_fails_and_the_flag_is_shown_with_it(git_repo: Path) -> None:
    """AC2 loses its scenario while AC3 is newly excluded: the check fails for AC2 and lists the
    flagged exclusion too."""
    base = _pr(git_repo, approved=APPROVED, spec=EXCLUDED)
    _write(git_repo, f"{FEATURES}/streak.feature", SCENARIOS.replace("@AC2", "@AC1"))
    _commit(git_repo, "retag")
    result = _check(git_repo, base)
    assert result.passed is False
    assert "AC2: A learner with no lessons sees an empty streak." in result.message
    assert "new in this PR" in result.message and "AC3" in result.message


@pytest.mark.spec016_AC7
def test_the_ci_check_shows_the_flag(git_repo: Path) -> None:
    """The check CI runs on every push gives the same flag."""
    base = _pr(git_repo, approved=APPROVED, spec=EXCLUDED)
    github = FakeGitHub(head_sha=git(git_repo, "rev-parse", "HEAD"))
    context = PrContext(load_project(git_repo), github, APPROVERS, TRUSTED)
    result = ac_coverage.check_pr(git_repo, context, pr=7, base=base)
    assert "new in this PR" in _row(result, "AC3")


class _Claude:
    """Stands in for Claude: a run that succeeds at once, without touching the files."""

    def __call__(self, command: list[str], env: dict[str, str]) -> str:
        """Return a successful result message."""
        return json.dumps({"type": "result", "subtype": "success", "num_turns": 3})


@pytest.mark.spec016_AC7
def test_the_tests_step_posts_the_flag_on_the_pr(git_repo: Path) -> None:
    """After the tests step the coverage comment on the PR carries the flag."""
    base = _pr(git_repo, approved=APPROVED, spec=EXCLUDED)
    github = FakeGitHub(head_sha=git(git_repo, "rev-parse", "HEAD"))
    github.base_sha = base
    github.post_as("the-owner", "/approve-spec")
    approve_plan(github)
    run_step(
        "tests",
        7,
        PrContext(load_project(git_repo), github, APPROVERS, TRUSTED),
        ClaudeRun(_Claude(), repo=git_repo),
    )
    assert any("new in this PR" in c.body for c in github.stored)


@pytest.mark.spec016_AC8
def test_the_comparison_changes_no_file(git_repo: Path) -> None:
    """The working tree and git's status are the same before and after the check."""
    base = _pr(git_repo, approved=APPROVED, spec=EXCLUDED)
    project: Project = load_project(git_repo)
    before = {
        p: p.read_bytes() for p in git_repo.rglob("*") if p.is_file() and ".git/" not in str(p)
    }
    status = git(git_repo, "status", "--porcelain")
    ac_coverage.check_pr_files(git_repo, project, base=base, head="HEAD")
    after = {
        p: p.read_bytes() for p in git_repo.rglob("*") if p.is_file() and ".git/" not in str(p)
    }
    assert after == before
    assert git(git_repo, "status", "--porcelain") == status
