"""AC coverage check (spec 007, plan 007): every criterion of a spec has a tagged scenario.

Stubs only: the tests for spec 007 are written first and must fail before this is built.
"""

from dataclasses import dataclass
from pathlib import Path

from vidhi.github import GitHub
from vidhi.project import Project


@dataclass(frozen=True)
class CoverageResult:
    """The check's verdict and the Markdown message shown on the PR, in the log and summary."""

    passed: bool
    message: str


def check_spec(repo: Path, project: Project, spec: str) -> CoverageResult:
    """Compare one spec's criteria with the project's scenarios (not built yet)."""
    raise NotImplementedError


def check_pr_files(repo: Path, project: Project, *, base: str, head: str) -> CoverageResult:
    """Find the spec the PR delivers and check it (not built yet)."""
    raise NotImplementedError


def check_pr(
    repo: Path, project: Project, github: GitHub, *, pr: int, base: str, trusted: frozenset[str]
) -> CoverageResult:
    """The CI check for one PR (not built yet)."""
    raise NotImplementedError


def main() -> None:
    """Console entry point `harness-ac-coverage` (not built yet)."""
    raise NotImplementedError
