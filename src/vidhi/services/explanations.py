"""Names the Python code of a PR that nobody explained, so that no reviewer has to."""

from pathlib import Path

from vidhi.adapters.git import run_git
from vidhi.core.context import PrContext
from vidhi.core.explanations import Explained, check_explanations, is_code
from vidhi.core.github import GitHub
from vidhi.core.outcome import Outcome
from vidhi.services.one_comment import keep_comment

# The most lines a comment shows, so that it stays readable and GitHub accepts it.
MOST_LINES = 200
ALL_EXPLAINED = "Every Python function, method and class in the changed files has an explanation."


def check_pushed(context: PrContext[GitHub], pr: int, repo: Path) -> Outcome | None:
    """Check the files the PR adds or changes, as the engineer's checkout has them. None when
    everything is explained."""
    base = context.github.pull_request(pr).base_sha
    names = run_git(repo, "diff", "--name-only", "--diff-filter=d", "-z", f"{base}...HEAD")
    paths = names.split("\0")
    found = check_explanations(
        (path, run_git(repo, "show", f"HEAD:{path}")) for path in paths if is_code(path)
    )
    _report(context, pr, found)
    if not found.missing:
        return None
    outcome = Outcome(code=1)
    outcome.warn("\n".join(_shortened(found.missing)))
    return outcome


def missing_before_review(context: PrContext[GitHub], pr: int) -> list[str]:
    """What has no explanation in the PR as GitHub has it, one line each."""
    github = context.github
    head = github.pull_request(pr).head_sha
    texts = (
        (path, github.file_text(path, head)) for path in github.changed_files(pr) if is_code(path)
    )
    # A file the PR removes has no text.
    found = check_explanations((path, text) for path, text in texts if text is not None)
    _report(context, pr, found)
    return _shortened(found.missing)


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
