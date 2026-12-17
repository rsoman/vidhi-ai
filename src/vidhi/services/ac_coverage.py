"""Finds a PR's spec and scenarios in the repository and runs the coverage check on them.

Reads git and the working tree only; it changes nothing. The rules (what a criterion is, what a
tag is, how they are compared) are in vidhi.core.ac_coverage.
"""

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
    """Compare one spec (a path inside repo, like specs/007-name.md) with the project's scenarios.

    How: the spec's number comes from its file name; a name that is not a spec file, or a file
    that is not there, fails and says which spec was looked for. approved is the spec's criteria
    as the base branch has them (approved_criteria), used to flag exclusions the owner has not
    approved; None, as in a run by hand, flags nothing.
    """
    found = SPEC_FILE.match(spec)
    if found is None or not (repo / spec).is_file():
        return failed(f"The check looked for spec {spec} and could not find it.")
    criteria = read_criteria((repo / spec).read_text(encoding="utf-8"))
    scenarios = project_scenarios(repo, project)
    return compare(spec, criteria, scenarios, int(found.group(1)), approved=approved)


def approved_criteria(repo: Path, base: str, spec: str) -> list[Criterion] | None:
    """The spec's criteria as the base commit has them, or None when the base has no such file.

    Why: what the base branch holds is what the owner approved, because a spec reaches it through
    its own PR. A spec the PR adds has no approved copy yet: it is being approved right now.

    How: `git cat-file -e base:spec` tells whether the file exists at base (it fails when not),
    then `git show` reads it. The base is resolved first, so a value that looks like an option is
    refused. A byte that is not UTF-8 is replaced with a placeholder character, because this
    text is quoted in PR comments, which cannot carry the stand-in characters run_git uses.
    """
    revision = f"{commit_id(repo, base)}:{spec}"
    try:
        run_git(repo, "cat-file", "-e", revision)
    except subprocess.CalledProcessError:
        return None
    text = run_git(repo, "show", revision)
    return read_criteria(text.encode("utf-8", "surrogateescape").decode("utf-8", "replace"))


def project_scenarios(repo: Path, project: Project) -> list[Scenario]:
    """Every scenario in the `.feature` files git tracks under the project's test paths.

    Why tracked files only: a file that was never committed is not on the PR.

    How: `git ls-files -z` lists tracked paths unquoted and NUL-separated; those ending in
    .feature under `[paths] tests` are read from the working tree, in path order.
    """
    listed = run_git(repo, "ls-files", "-z").split("\0")
    paths = sorted(p for p in listed if p.endswith(".feature") and matches(p, project.tests))
    scenarios: list[Scenario] = []
    for path in paths:
        if (repo / path).is_file():
            scenarios += read_scenarios((repo / path).read_text(encoding="utf-8"), path)
    return scenarios


def spec_of_pr(repo: Path, *, base: str, head: str) -> tuple[str | None, str]:
    """The spec file the PR delivers, or None with the reason there is none.

    How: `git diff --name-status base...head` (from where the PR left base) lists added and
    changed files; of those, the spec files count. Exactly one added spec wins; with none added,
    exactly one changed spec wins. Several at the same level, or none, is a reason to fail.
    """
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
    """The check CI runs on every push to a PR.

    Why it can wait: a spec still under review has no scenarios yet, and failing it would only add
    noise. So a PR is checked once its tests step has run: it has a commit named `Scenarios:`, or a
    run record for the tests step from a trusted account. An agent can name its commits freely but
    cannot post a trusted run record, so a PR whose tests step really ran is always checked.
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
