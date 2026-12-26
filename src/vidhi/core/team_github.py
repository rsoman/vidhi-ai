"""What the team may read, search for and label on GitHub."""

import re

# The labels a step may put on or take off. The others start, steer or approve work, and only
# people and the harness set them.
TEAM_LABELS = ("owner:ai", "ai:spec-review", "ai:needs-human", "ai:needs-spec", "bug", "feature")
# What may be read: issues, pull requests, comments, commits and their checks.
READABLE = re.compile(
    r"issues/\d+(/comments)?|issues/comments/\d+|pulls/\d+(/(comments|files|reviews))?"
    r"|commits/[0-9a-f]{7,40}(/(check-runs|status))?"
)
# Words that would point a search at another repository.
ELSEWHERE = re.compile(r"\b(repo|org|user):", re.IGNORECASE)


def read_refusal(path: str, repository: str) -> str:
    """Why this path may not be read, or an empty text when it may."""
    if READABLE.fullmatch(short_path(path, repository)):
        return ""
    return (
        f"Not readable: {path}. Read an issue, a pull request, their comments, or a commit and "
        "its checks, such as issues/7/comments."
    )


def short_path(path: str, repository: str) -> str:
    """The path without the leading "repos/<owner>/<name>/" that people often give."""
    return path.lstrip("/").removeprefix(f"repos/{repository}/")


def search_refusal(words: str) -> str:
    """Why these search words may not be used, or an empty text when they may."""
    if not words.strip():
        return "Give the words to search for."
    if ELSEWHERE.search(words):
        return "A search covers this repository only; leave out repo:, org: and user:."
    return ""
