"""The checks after the engineer writes new tests: every criterion has a test, and each new test
fails for the right reason. The failing output is shown on the PR."""

from dataclasses import dataclass
from pathlib import Path

from vidhi.core.ac_coverage import CoverageResult
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.project import Project
from vidhi.core.red_output import red_output
from vidhi.core.replan import Redo
from vidhi.core.team_message import working
from vidhi.services.ac_coverage import check_pr_files
from vidhi.services.one_comment import keep_comment
from vidhi.services.red_check import RedResult, red_check


@dataclass(frozen=True)
class Verdict:
    """What both checks found about the PR's new tests."""

    coverage: CoverageResult
    red: RedResult


def judge_new_tests(repo: Path, project: Project, base: str, redo: Redo | None = None) -> Verdict:
    """Check the criteria have tests and run the new tests. It posts nothing."""
    coverage = check_pr_files(repo, project, base=base, head="HEAD")
    return Verdict(coverage, red_check(repo, project, base=base, redo=redo))


def check_new_tests(
    context: PrContext[GitHub], pr: int, repo: Path, *, redo: Redo | None = None
) -> Outcome:
    """Check every criterion has a test and the new tests fail for the right reason, and say on
    the PR what is wrong."""
    github = context.github
    base = github.pull_request(pr).base_sha
    verdict = judge_new_tests(repo, context.project, base, redo)
    github.create_comment(pr, working(verdict.coverage.message))
    _show_failures(context, pr, verdict.red)
    lines = "\n".join(f"- {problem}" for problem in verdict.red.problems)
    if not verdict.coverage.passed:
        # Both are named at once, so one more run can put all of it right.
        if not verdict.red.passed:
            github.create_comment(pr, working(f"The new tests also need fixing:\n\n{lines}"))
        return _failed(verdict.coverage.message)
    if verdict.red.passed:
        return Outcome()
    github.create_comment(
        pr, working(f"Red check failed. Fix these before `/review-tests`:\n\n{lines}")
    )
    return _failed(f"Red check failed:\n{lines}")


def _failed(message: str) -> Outcome:
    """A failed result with its message."""
    outcome = Outcome(code=1)
    outcome.warn(message)
    return outcome


def show_red_output(context: PrContext[GitHub], pr: int, repo: Path) -> RedResult:
    """Run the PR's new tests and show on the PR how they fail."""
    base = context.github.pull_request(pr).base_sha
    red = red_check(repo, context.project, base=base)
    _show_failures(context, pr, red)
    return red


def _show_failures(context: PrContext[GitHub], pr: int, red: RedResult) -> None:
    """Keep the one comment that shows how the new tests fail."""
    text = red_output(list(red.failures))
    keep_comment(context, pr, "red-output", text, start=bool(red.failures))
