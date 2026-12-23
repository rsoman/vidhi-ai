"""Starts and checks the merge that brings a conflicting PR up to date with the default branch."""

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.core.commands import RUN_NEXT
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.core.paths import matches

# GitHub works out whether a PR can merge after a push, so an unknown answer is asked again.
ASKS = 3
WAIT_SECONDS = 2.0
# git wants a name to start a merge, though nothing is committed by it.
MERGE_NAME = {
    "GIT_COMMITTER_NAME": "vidhi",
    "GIT_COMMITTER_EMAIL": "vidhi@users.noreply.github.com",
}


@dataclass(frozen=True)
class Merge:
    """A merge that was started: the commit before it and the files that conflict, or why it
    could not start."""

    before: str = ""
    branch: str = ""
    files: tuple[str, ...] = ()
    refusal: str = ""


def conflicts(context: PrContext[GitHub], pr: int) -> bool:
    """Whether GitHub says the PR cannot be merged. Still unknown after a few asks means no."""
    for attempt in range(ASKS):
        if attempt:
            time.sleep(WAIT_SECONDS)
        mergeable = context.github.pull_request(pr).mergeable
        if mergeable is not None:
            return not mergeable
    return False


def start_merge(context: PrContext[GitHub], pr: int, repo: Path, env: dict[str, str]) -> Merge:
    """Merge the default branch into the checkout without committing, so the engineer finishes it.
    env is the run's own, which holds the sign-in for the fetch."""
    pull = context.github.pull_request(pr)
    # New files count too, so that undoing the merge can never delete one of the owner's.
    if run_git(repo, "status", "--porcelain"):
        return Merge(refusal="The checkout has uncommitted files; commit or stash them first.")
    head = run_git(repo, "rev-parse", "HEAD").strip()
    if head != pull.head_sha:
        return Merge(refusal=f"Check out the branch of PR {pr} at its latest commit first.")
    try:
        run_git(repo, "fetch", "-q", "origin", pull.base_ref, added_env=env)
        _merge_fetched(repo, {**MERGE_NAME, **env})
    except subprocess.CalledProcessError as error:
        return Merge(refusal=f"The default branch could not be merged: {error.stderr}")
    files = tuple(p for p in _diff(repo, "--diff-filter=U") if p)
    merge = Merge(before=head, branch=_branch(repo), files=files)
    refusal = _refuse_protected(context, files)
    if refusal:
        _undo(context, pr, repo, merge)
        return Merge(refusal=refusal)
    return merge


def _merge_fetched(repo: Path, env: dict[str, str]) -> None:
    """Start the merge of what was just fetched; conflicts are expected."""
    try:
        run_git(repo, "merge", "--no-commit", "--no-ff", "FETCH_HEAD", added_env=env)
    except subprocess.CalledProcessError as error:
        if error.returncode != 1:
            raise


def _branch(repo: Path) -> str:
    """The name of the branch the checkout is on."""
    return run_git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()


def _diff(repo: Path, *args: str) -> list[str]:
    """The names git diff lists with these options."""
    return run_git(repo, "diff", "--name-only", "-z", *args).split("\0")


def _refuse_protected(context: PrContext[GitHub], files: tuple[str, ...]) -> str:
    """Why the team may not solve these conflicts, or "" when it may."""
    project = context.project
    protected = (*project.forbidden, *project.owner_only, *project.secrets)
    hit = [path for path in files if matches(path, protected)]
    if not hit:
        return ""
    return (
        f"These files conflict with the default branch and no role may change them: "
        f"{', '.join(hit)}. Merge the default branch into the PR's branch yourself, then comment "
        f"`{RUN_NEXT.word}`."
    )


def check_merge(
    context: PrContext[GitHub], pr: int, repo: Path, merge: Merge, *, finished: bool
) -> Outcome | None:
    """The step is done only when the default branch is merged in, pushed and free of conflict
    marks. Anything that was not pushed is undone otherwise."""
    problem = _problem(context, pr, repo, merge) if finished else ""
    if finished and not problem:
        return None
    _undo(context, pr, repo, merge)
    if not finished:
        return None
    outcome = Outcome(code=1)
    outcome.warn(problem)
    return outcome


def _problem(context: PrContext[GitHub], pr: int, repo: Path, merge: Merge) -> str:
    """What is wrong with the merge, or "" when it is complete."""
    if _branch(repo) != merge.branch:
        return (
            f"The checkout is no longer on {merge.branch}, so nothing was undone. Check the "
            "checkout yourself."
        )
    head = run_git(repo, "rev-parse", "HEAD").strip()
    if _half_done(repo) or head == merge.before:
        return "The default branch is not merged: the merge was not committed."
    if not _pushed(context, pr, head):
        return "The default branch is not merged on the PR: the merge was not pushed."
    marked = [path for path in merge.files if _has_marks(repo, path)]
    if marked:
        return f"A conflict mark is left in: {', '.join(marked)}."
    return ""


def _pushed(context: PrContext[GitHub], pr: int, head: str) -> bool:
    """Whether the PR is at this commit. GitHub can be a moment late, so it is asked again."""
    for attempt in range(ASKS):
        if attempt:
            time.sleep(WAIT_SECONDS)
        if context.github.pull_request(pr).head_sha == head:
            return True
    return False


def _half_done(repo: Path) -> bool:
    """Whether a merge is still waiting to be committed."""
    return (repo / run_git(repo, "rev-parse", "--git-path", "MERGE_HEAD").strip()).exists()


def _has_marks(repo: Path, path: str) -> bool:
    """Whether the committed file still holds a line git adds around a conflict."""
    if not run_git(repo, "ls-tree", "--name-only", "HEAD", "--", path):
        return False
    text = run_git(repo, "show", f"HEAD:{path}")
    return any(line.startswith(("<<<<<<<", ">>>>>>>")) for line in text.splitlines())


def _undo(context: PrContext[GitHub], pr: int, repo: Path, merge: Merge) -> None:
    """Put the checkout back as it was, unless the merge already reached the PR. Another branch is
    never touched. Everything was committed when the merge started, so nothing of the owner's is
    lost."""
    if _branch(repo) != merge.branch:
        return
    head = run_git(repo, "rev-parse", "HEAD").strip()
    if head == merge.before or context.github.pull_request(pr).head_sha != head:
        run_git(repo, "reset", "-q", "--hard", merge.before)
