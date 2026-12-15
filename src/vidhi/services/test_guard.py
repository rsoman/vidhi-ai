"""CI test guard (plan "Guardrails", spec 002 AC12).

After the freeze point (the commit the test review passed), a frozen test file may not be changed
or deleted unless the owner allowed it. New test files are fine, and so are new lines appended at
the end of a frozen file (new tests), as long as the frozen content above them is untouched.
An AI PR with implementation commits but no freeze point fails: its tests were never reviewed.
"""

import argparse
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git import commit_id
from vidhi.adapters.github_rest import Comment, GitHub, GitHubError
from vidhi.core.owner import is_approver_comment
from vidhi.core.paths import matches
from vidhi.core.project import Project, ProjectConfigError, load_project
from vidhi.core.run_record import read_run_records
from vidhi.services.run_step import FREEZE_STEPS


@dataclass(frozen=True)
class GuardResult:
    """Whether the test guard passed, and the message CI prints either way."""

    passed: bool
    message: str


def check_tests(
    repo: Path, project: Project, *, freeze: str | None, head: str, allowed: bool
) -> GuardResult:
    """Fail if a test file frozen at the freeze point was changed or deleted (spec 002 AC12).

    Why: once the lead engineer has reviewed the tests against the ACs, an engineer agent must not
    make code pass by bending the tests. How: no freeze point with implementation present fails (the
    tests were never reviewed); the owner's /allow-test-change passes; otherwise each test file
    changed since the freeze must be new, or have new lines only at its end.
    """
    if freeze is None:
        return GuardResult(False, "Implementation commits but no freeze point: tests not reviewed.")
    if allowed:
        return GuardResult(True, "The owner allowed test changes (/allow-test-change).")
    try:
        # The freeze point comes from a PR comment: resolve it before git sees it, so a value
        # such as "--output=x" is refused instead of read as an option.
        freeze, head = commit_id(repo, freeze), commit_id(repo, head)
    except ValueError as error:
        return GuardResult(False, f"Freeze point unusable: {error}.")
    broken: list[str] = []
    for status, path in _changes(repo, freeze, head):
        if not matches(path, project.tests) or status == "A":
            continue
        if status == "M" and _only_appended(repo, freeze, head, path):
            continue
        broken.append(path)
    if broken:
        return GuardResult(False, "Frozen tests changed or deleted: " + ", ".join(broken))
    return GuardResult(True, "No frozen test changed.")


def _git(repo: Path, *args: str) -> str:
    """Run git in repo with fixed arguments and return its output.

    A list of arguments and no shell, so no file name can inject a command; check=True turns a git
    failure into an exception instead of an empty answer that would look like "nothing changed".
    """
    result = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        ["git", "-C", str(repo), *args],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def _changes(repo: Path, freeze: str, head: str) -> list[tuple[str, str]]:
    """(status, path) per file changed since the freeze point. Renames count as delete + add.

    How: -z makes git write each status and each path as its own NUL-terminated field, never
    quoted, so a path with a quote, a tab or a newline comes back exactly as it is. The fields
    then pair up as status, path, status, path.
    """
    out = _git(repo, "diff", "--name-status", "--no-renames", "-z", freeze, head)
    fields = out.split("\0")[:-1]  # the output ends with a NUL, which leaves one empty field
    return [(status[:1], path) for status, path in zip(fields[::2], fields[1::2], strict=True)]


def _only_appended(repo: Path, freeze: str, head: str, path: str) -> bool:
    """True if the frozen content is an exact prefix of the new file: only new lines at the end.

    Lines inserted anywhere else, even without deleting any (a skip marker, an early return),
    change a frozen test and fail the guard.
    """
    before = _git(repo, "show", f"{freeze}:{path}")
    after = _git(repo, "show", f"{head}:{path}")
    # A frozen file without a final newline would let text be added to its last line.
    whole_lines = before == "" or before.endswith("\n")
    return whole_lines and len(after) > len(before) and after.startswith(before)


def check_pr(
    repo: Path,
    project: Project,
    github: GitHub,
    *,
    pr: int,
    base: str,
    approvers: frozenset[str],
    trusted: frozenset[str],
) -> GuardResult:
    """Guard an AI-built PR in CI: freeze point from trusted run records, permission from an
    approver (vidhi.services.run_step.approvers; any of them, spec 001 AC15).

    Why: CI cannot trust a freeze point or an /allow comment that anyone could post, so both are
    read from the PR's comments and kept only from trusted authors.

    How:
    1. a PR without the owner:ai label is not guarded (the owner's own work);
    2. a change to a protected path fails unless the owner commented /allow-protected-change;
    3. the latest freeze point comes from run records posted by trusted accounts;
    4. with no freeze point, a PR that has only scenario or red commits passes (nothing built yet);
       otherwise check_tests runs, with the owner's /allow-test-change as the permission.
    """
    pull = github.pull_request(pr)
    if "owner:ai" not in pull.labels:
        return GuardResult(True, "Not an AI-built PR (no owner:ai label); not guarded.")
    comments = github.comments(pr)
    protected = _protected_changes(repo, project, base, pull.head_sha)
    if protected and not _owner_said(comments, approvers, "/allow-protected-change"):
        return GuardResult(
            False,
            "AI-built PR changes protected paths: "
            + ", ".join(protected)
            + ". The owner can allow it with /allow-protected-change.",
        )
    records = read_run_records(comments, project=project.id, trusted=trusted)
    # Only a clean test review (or bug check) sets a freeze point; a freeze field on any other
    # record is ignored.
    freezes = [
        str(r.fields["freeze"])
        for r in records
        if "freeze" in r.fields and r.fields["step"] in FREEZE_STEPS and r.fields["outcome"] == "ok"
    ]
    allowed = _owner_said(comments, approvers, "/allow-test-change")
    if not freezes:
        if not _implementation_commits(repo, base, pull.head_sha):
            return GuardResult(True, "No implementation commits yet; nothing to guard.")
        return check_tests(repo, project, freeze=None, head=pull.head_sha, allowed=allowed)
    return check_tests(repo, project, freeze=freezes[-1], head=pull.head_sha, allowed=allowed)


def _owner_said(comments: list[Comment], approvers: frozenset[str], command: str) -> bool:
    """Whether an approver posted this command, as the first word of a comment.

    Why: /allow-test-change and /allow-protected-change lift a guard, so only the owner's own
    comment may do it. How: keep comments an approver wrote themselves (vidhi.core.owner: one of the
    approvers' logins and no Claude footer) whose first word is exactly the command. No approvers
    (the variable is unset) match nobody, not even an author with no login, and
    "/allow-test-changes" is not "/allow-test-change".
    """
    return any(
        is_approver_comment(c, approvers) and c.body.split(maxsplit=1)[:1] == [command]
        for c in comments
    )


def _protected_changes(repo: Path, project: Project, base: str, head: str) -> list[str]:
    """The files the PR changes (base to head) that fall under the project's forbidden paths.

    How: both commits are resolved first (so neither can be read as an option); three dots compare
    from where the PR left base, so newer commits on base are not counted as its own; -z gives
    each path unquoted and NUL-terminated, so a quote, tab or newline in a name cannot hide it.
    """
    span = f"{commit_id(repo, base)}...{commit_id(repo, head)}"
    out = _git(repo, "diff", "--name-only", "--no-renames", "-z", span)
    return [path for path in out.split("\0") if path and matches(path, project.forbidden)]


def _implementation_commits(repo: Path, base: str, head: str) -> bool:
    """True if any commit other than a merge, a `Scenarios:` or a `Red:` commit is on the PR.

    Why: before the test review only scenarios and failing tests exist, so there is nothing a
    frozen test could be protecting yet.
    """
    subjects = _git(repo, "log", "--no-merges", "--format=%s", f"{base}..{head}").splitlines()
    return any(not s.startswith(("Scenarios:", "Red:")) for s in subjects)


def main() -> None:
    """Console entry point `harness-test-guard` for CI.

    Exit codes: 0 passed, 1 frozen tests changed, 2 the settings are invalid or GitHub failed.
    With --pr it reads the freeze point and the owner's permission from the PR (CI); without it,
    they are given as --freeze and --allow (by hand).
    """
    # Imported here: step pulls in the Claude runner, which the by-hand mode does not need.
    from vidhi.services.run_step import approvers, client_for, trusted_accounts

    parser = argparse.ArgumentParser(description="Fail if frozen tests changed (spec 002 AC12).")
    parser.add_argument("--pr", type=int, help="guard this PR: freeze point and permission from it")
    parser.add_argument("--base", help="with --pr: the PR's base commit")
    parser.add_argument("--freeze", help="without --pr: commit SHA of the freeze point")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--allow", action="store_true", help="the owner allowed test changes")
    args = parser.parse_args()
    root = Path.cwd()
    try:
        project = load_project(root)
    except ProjectConfigError as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    if args.pr is not None:
        if not args.base:
            parser.error("--pr needs --base")
        try:
            result = check_pr(
                root,
                project,
                client_for(project),
                pr=args.pr,
                base=args.base,
                approvers=approvers(project),
                trusted=trusted_accounts(project),
            )
        except (GitHubError, ValueError) as error:
            # GitHub unreachable or a bad agent slug: say so plainly and fail, never pass.
            print(error, file=sys.stderr)
            sys.exit(2)
    else:
        result = check_tests(root, project, freeze=args.freeze, head=args.head, allowed=args.allow)
    print(result.message)
    sys.exit(0 if result.passed else 1)
