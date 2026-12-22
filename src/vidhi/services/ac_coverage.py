"""Finds a PR's spec and scenarios and runs the coverage check on them. It changes nothing."""

import subprocess
from pathlib import Path

from vidhi.adapters.git import commit_id, run_git
from vidhi.core.ac_coverage import (
    SPEC_FILE,
    CoverageResult,
    Criterion,
    compare,
    failed,
    read_criteria,
)
from vidhi.core.context import PrContext
from vidhi.core.feature_tags import Scenario, read_scenarios
from vidhi.core.github import GitHub
from vidhi.core.paths import matches
from vidhi.core.project import Project
from vidhi.core.run_record import read_run_records

# Where specs live in every project.
SPECS_FOLDER = "specs/"
# The tests step names its first commit like this; it shows the scenarios were written.
SCENARIOS_COMMIT = "Scenarios:"


def check_spec(
    repo: Path, project: Project, spec: str, *, approved: list[Criterion] | None = None
) -> CoverageResult:
    """Compare one spec with the project's scenarios. approved is the owner's approved criteria, or
    None to flag nothing.
    """
    found = SPEC_FILE.match(spec)
    if found is None or not (repo / spec).is_file():
        return failed(f"The check looked for spec {spec} and could not find it.")
    criteria = read_criteria((repo / spec).read_text(encoding="utf-8"))
    scenarios = project_scenarios(repo, project)
    return compare(spec, criteria, scenarios, int(found.group(1)), approved=approved)


def approved_criteria(repo: Path, base: str, spec: str) -> list[Criterion] | None:
    """The criteria of the spec as the base branch has it, which is what the owner approved, or None
    for a new spec.
    """
    revision = f"{commit_id(repo, base)}:{spec}"
    try:
        run_git(repo, "cat-file", "-e", revision)
    except subprocess.CalledProcessError:
        return None
    text = run_git(repo, "show", revision)
    return read_criteria(text.encode("utf-8", "surrogateescape").decode("utf-8", "replace"))


def project_scenarios(repo: Path, project: Project) -> list[Scenario]:
    """Every scenario in the feature files that git tracks in the test folders."""
    listed = run_git(repo, "ls-files", "-z").split("\0")
    paths = sorted(p for p in listed if p.endswith(".feature") and matches(p, project.tests))
    scenarios: list[Scenario] = []
    for path in paths:
        if (repo / path).is_file():
            scenarios += read_scenarios((repo / path).read_text(encoding="utf-8"), path)
    return scenarios


def spec_of_pr(repo: Path, *, base: str, head: str) -> tuple[str | None, str]:
    """The spec file the PR delivers, or None with the reason."""
    span = f"{commit_id(repo, base)}...{commit_id(repo, head)}"
    fields = run_git(repo, "diff", "--name-status", "--no-renames", "-z", span).split("\0")[:-1]
    pairs = list(zip(fields[::2], fields[1::2], strict=True))
    for status in ("A", "M"):
        specs = sorted(path for s, path in pairs if s.startswith(status) and SPEC_FILE.match(path))
        if len(specs) == 1:
            return specs[0], ""
        if specs:
            return None, "The PR delivers more than one spec: " + ", ".join(specs) + "."
    return None, (
        f"The check looked for a spec file the PR adds or changes under `{SPECS_FOLDER}` and "
        "found no spec."
    )


def check_pr_files(repo: Path, project: Project, *, base: str, head: str) -> CoverageResult:
    """Find the spec the PR delivers (base to head) and check it; no spec fails."""
    spec, reason = spec_of_pr(repo, base=base, head=head)
    if spec is None:
        return failed(reason)
    return check_spec(repo, project, spec, approved=approved_criteria(repo, base, spec))


def check_pr(repo: Path, context: PrContext[GitHub], *, pr: int, base: str) -> CoverageResult:
    """The check CI runs on every push. It waits until the PR's tests step has run, because before
    that there are no scenarios.
    """
    head = context.github.pull_request(pr).head_sha
    subjects = run_git(repo, "log", "--no-merges", "--format=%s", f"{base}..{head}").splitlines()
    records = read_run_records(
        context.github.comments(pr), project=context.project.id, trusted=context.trusted
    )
    ran = any(s.startswith(SCENARIOS_COMMIT) for s in subjects) or any(
        r.fields.get("step") == "tests" for r in records
    )
    if not ran:
        return CoverageResult(True, "AC coverage not checked yet: the tests step has not run.")
    return check_pr_files(repo, context.project, base=base, head=head)
