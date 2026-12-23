"""The checks after the engineer writes new tests: every criterion has a test, and each new test
fails for the right reason. The failing output is shown on the PR."""

from pathlib import Path

from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.red_output import red_output
from vidhi.services.ac_coverage import check_pr_files
from vidhi.services.one_comment import keep_comment
from vidhi.services.red_check import RedResult, red_check


def check_new_tests(context: PrContext[GitHub], pr: int, repo: Path) -> Outcome:
    """Check every criterion has a test and the new tests fail for the right reason."""
    github = context.github
    base = github.pull_request(pr).base_sha
    coverage = check_pr_files(repo, context.project, base=base, head="HEAD")
    github.create_comment(pr, coverage.message)
    red = show_red_output(context, pr, repo)
    if not coverage.passed:
        return _failed(coverage.message)
    if red.passed:
        return Outcome()
    lines = "\n".join(f"- {problem}" for problem in red.problems)
    github.create_comment(pr, f"Red check failed. Fix these before `/review-tests`:\n\n{lines}")
    return _failed(f"Red check failed:\n{lines}")


def _failed(message: str) -> Outcome:
    """A failed result with its message."""
    outcome = Outcome(code=1)
    outcome.warn(message)
    return outcome


def show_red_output(context: PrContext[GitHub], pr: int, repo: Path) -> RedResult:
    """Run the PR's new tests and show on the PR how they fail, in the one comment for that."""
    base = context.github.pull_request(pr).base_sha
    red = red_check(repo, context.project, base=base)
    text = red_output(list(red.failures))
    keep_comment(context, pr, "red-output", text, start=bool(red.failures))
    return red
