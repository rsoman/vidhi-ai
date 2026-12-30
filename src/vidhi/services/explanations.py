"""Names the Python code of a PR that nobody explained, so that no reviewer has to."""

from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.core.context import PrContext
from vidhi.core.explanations import Explained, check_explanations, is_code
from vidhi.core.github import GitHub
from vidhi.services.one_comment import keep_comment

# The most lines a comment shows, so that it stays readable and GitHub accepts it.
MOST_LINES = 200
ALL_EXPLAINED = "Every Python function, method and class in the changed files has an explanation."


def report_pushed(context: PrContext[GitHub], pr: int, repo: Path) -> None:
    """Say on the PR what is not explained in the files it adds or changes, as the engineer's
    checkout has them."""
    _report(context, pr, unexplained_in_checkout(context.github, pr, repo))


def unexplained_in_checkout(github: GitHub, pr: int, repo: Path) -> Explained:
    """What has no explanation in the files the PR adds or changes, as the checkout has them."""
    base = github.pull_request(pr).base_sha
    start = run_git(repo, "merge-base", base, "HEAD").strip()
    names = run_git(repo, "diff", "--name-only", "--diff-filter=d", "-z", f"{base}...HEAD")
    paths = [path for path in names.split("\0") if is_code(path)]
    before = {
        path: run_git(repo, "show", f"{start}:{path}")
        for path in paths
        if run_git(repo, "ls-tree", "--name-only", start, "--", path)
    }
    texts = ((path, run_git(repo, "show", f"HEAD:{path}")) for path in paths)
    return check_explanations(texts, before)


def missing_before_review(context: PrContext[GitHub], pr: int) -> list[str]:
    """What has no explanation in the PR as GitHub has it, one line each, also said on the PR."""
    found = _check_commit(context, pr, context.github.pull_request(pr).head_sha)
    _report(context, pr, found)
    return _shortened(found.missing)


def missing_at(context: PrContext[GitHub], pr: int, commit: str) -> bool:
    """Whether some code had no explanation at an earlier commit of the PR."""
    return bool(_check_commit(context, pr, commit).missing)


def _check_commit(context: PrContext[GitHub], pr: int, commit: str) -> Explained:
    """Check the files the PR changes, as they are at this commit."""
    github = context.github
    base = github.pull_request(pr).base_sha
    paths = [path for path in github.changed_files(pr) if is_code(path)]
    # Compared with where the PR left the default branch, so that what changed there since does not
    # count as the PR's own change.
    start = github.merge_base(base, commit)
    before = {path: text for path in paths if (text := github.file_text(path, start)) is not None}
    # A file the PR removes has no text.
    texts = ((path, text) for path in paths if (text := github.file_text(path, commit)) is not None)
    return check_explanations(texts, before)


def _shortened(lines: tuple[str, ...]) -> list[str]:
    """The first lines, and how many more there are."""
    more = len(lines) - MOST_LINES
    return [*lines[:MOST_LINES], *([f"And {more} more."] if more > 0 else [])]


def _report(context: PrContext[GitHub], pr: int, found: Explained) -> None:
    """Say on the PR what the check found. Nothing to say starts no comment."""
    lines = [*(_shortened(found.missing) or [ALL_EXPLAINED]), *_shortened(found.unread)]
    text = "**Explanations in the code** (checked by the harness)\n\n" + "\n".join(
        f"- {line}" for line in lines
    )
    keep_comment(context, pr, "explanations", text, start=bool(found.missing or found.unread))
