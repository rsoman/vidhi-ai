"""What the team may read, search for and label on GitHub."""

import re

from vidhi.core.commands import owner_command_pattern

# The labels a step may put on or take off. The others start, steer or approve work, and only
# people and the harness set them.
TEAM_LABELS = ("owner:ai", "ai:spec-review", "ai:needs-human", "ai:needs-spec", "bug", "feature")
# The hidden lines the steps end their comments with. Every other one is a record of the harness.
TEAM_MARKERS = frozenset(
    {
        "accepted-risk",
        "bug-check",
        "design",
        "qa",
        "questions",
        "review",
        "spec-review",
        "test-review",
        "walkthrough",
    }
)
HIDDEN_LINE = re.compile(r"<!--\s*harness-([a-z-]*)([^>]*)", re.IGNORECASE)
# What may be read: issues, pull requests, comments, commits and their checks.
READABLE = re.compile(
    r"issues/\d+(/(comments|events))?|issues/comments/\d+"
    r"|pulls/\d+(/(comments|commits|files|reviews))?"
    r"|commits/[0-9a-f]{7,40}(/(check-runs|status))?|labels|milestones"
)
# What would let a search look for one thing or another, and so past the repository.
ALTERNATIVES = re.compile(r"[()]|(?<!\S)OR(?!\S)", re.IGNORECASE)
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
    if ALTERNATIVES.search(words):
        return "Search for one thing at a time, without OR or brackets."
    return ""


def text_refusal(text: str) -> str:
    """Why the team may not post this text, or an empty text when it may."""
    for kind, rest in HIDDEN_LINE.findall(text):
        # Only the issue step counts its own questions; the harness counts for the others.
        own_count = kind.lower() != "questions" or "step=issue" in rest.split()
        if kind.lower() not in TEAM_MARKERS or not own_count:
            return "The text holds a hidden line that only the harness writes."
    command = owner_command_pattern().search(text)
    if command:
        return f"The text holds a command only an approver gives: {command.group(0)}. Reword it."
    return ""
