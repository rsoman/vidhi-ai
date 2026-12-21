"""The two checks after the engineer writes new tests: every criterion has a test, and each new
test fails for the right reason."""

from pathlib import Path

from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project
from vidhi.services.ac_coverage import check_pr_files
from vidhi.services.red_check import red_check


def check_new_tests(github: GitHub, project: Project, pr: int, repo: Path) -> Outcome:
    """Check that every criterion has a test, then that the new tests fail for the right reason.

    Results go on the PR. A missing test stops here, before any time is spent running tests.
    """
    coverage = check_pr_files(repo, project, base=github.pull_request(pr).base_sha, head="HEAD")
    github.create_comment(pr, coverage.message)
    if not coverage.passed:
        return _failed(coverage.message)
    return _red_check(github, project, pr, repo)


def _red_check(github: GitHub, project: Project, pr: int, repo: Path) -> Outcome:
    """Run the new tests. Each must fail because the feature is missing, not for another reason."""
    result = red_check(repo, project, base=github.pull_request(pr).base_sha)
    if result.passed:
        return Outcome()
    lines = "\n".join(f"- {problem}" for problem in result.problems)
    github.create_comment(pr, f"Red check failed. Fix these before `/review-tests`:\n\n{lines}")
    return _failed(f"Red check failed:\n{lines}")


def _failed(message: str) -> Outcome:
    """A failed result with its message."""
    outcome = Outcome(code=1)
    outcome.warn(message)
    return outcome
