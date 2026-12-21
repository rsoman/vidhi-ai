"""The two mechanical checks after a clean tests step: AC coverage, then the red check.

Why on their own: the team step (run_step) runs them only after the engineer's tests step, and
they post their own comments on the PR, so they are a unit of their own.
"""

from pathlib import Path

from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project
from vidhi.services.ac_coverage import check_pr_files
from vidhi.services.red_check import red_check


def _stop(outcome: Outcome, code: int, message: str) -> Outcome:
    """End the check here: add the message as an error line and set the exit code."""
    outcome.warn(message)
    outcome.code = code
    return outcome


def check_new_tests(github: GitHub, project: Project, pr: int, repo: Path) -> Outcome:
    """The two mechanical checks after a clean tests step: AC coverage, then the red check.

    Why this order: tests that miss a criterion are sent back before anyone spends time running
    them. A failed coverage check stops here, so the red check runs on the engineer's next round.

    How: the coverage list or the gaps are posted on the PR either way, so the owner sees the
    result; a gap returns the failure, and a pass goes on to the red check.
    """
    coverage = check_pr_files(repo, project, base=github.pull_request(pr).base_sha, head="HEAD")
    github.create_comment(pr, coverage.message)
    if not coverage.passed:
        return _stop(Outcome(), 1, coverage.message)
    return _red_check(github, project, pr, repo)


def _red_check(github: GitHub, project: Project, pr: int, repo: Path) -> Outcome:
    """Fail the step when a new test fails for the wrong reason, before anyone reviews the tests.

    How: run the red check from the PR's base commit to the checkout's HEAD; on problems, post
    them on the PR (so the engineer's next run and the owner see them), and return them as an
    error with code 1.
    """
    result = red_check(repo, project, base=github.pull_request(pr).base_sha)
    if result.passed:
        return Outcome()
    lines = "\n".join(f"- {problem}" for problem in result.problems)
    github.create_comment(pr, f"Red check failed. Fix these before `/review-tests`:\n\n{lines}")
    return _stop(Outcome(), 1, f"Red check failed:\n{lines}")
