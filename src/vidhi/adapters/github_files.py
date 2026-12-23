"""Lists the files of a commit on GitHub and adds a commit to a branch, without a checkout.
Also reads which issue a PR closes."""

import re
from collections.abc import Callable
from typing import Any, cast

from vidhi.core.github import GitHubError

# A line of a PR description that closes an issue. Only a line that starts with the closing word
# counts, so "this does not fix #12" links nothing.
CLOSES = re.compile(
    r"^[ \t]*(?:[-*][ \t]+)?(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?[ \t]+#(\d+)\b",
    re.IGNORECASE | re.MULTILINE,
)
# Sends one request (method, address, content) and returns GitHub's answer.
Send = Callable[[str, str, dict[str, Any] | None], dict[str, Any]]


def folder_files(send: Send, repository: str, folder: str, ref: str) -> list[str]:
    """The paths of the files in a folder at one commit."""
    data = send("GET", f"/repos/{repository}/git/trees/{ref}?recursive=1", None)
    if data.get("truncated"):
        raise GitHubError("The repository has too many files for GitHub to list them all.")
    items = cast(list[dict[str, Any]], data.get("tree") or [])
    paths = [str(item["path"]) for item in items if item.get("type") == "blob"]
    return [path for path in paths if path.startswith(folder)]


# Exempt from the argument limit: what to save and where, each named at the one call.
def commit_files(  # noqa: PLR0913
    send: Send, repository: str, *, branch: str, parent: str, files: dict[str, str], message: str
) -> str:
    """Add one commit with these files on top of parent, and return it. A branch that moved in the
    meantime is refused by GitHub, never overwritten."""
    git = f"/repos/{repository}/git"
    base = send("GET", f"{git}/commits/{parent}", None)["tree"]["sha"]
    entries = [
        {"path": path, "mode": "100644", "type": "blob", "content": text}
        for path, text in sorted(files.items())
    ]
    tree = send("POST", f"{git}/trees", {"base_tree": base, "tree": entries})["sha"]
    content = {"message": message, "tree": tree, "parents": [parent]}
    commit = str(send("POST", f"{git}/commits", content)["sha"])
    send("PATCH", f"{git}/refs/heads/{branch}", {"sha": commit, "force": False})
    return commit
