"""Lists the files of a commit on GitHub and adds a commit to a branch, without a checkout.
Also reads which issues a PR closes, the only place that does."""

import re
from collections.abc import Callable
from typing import Any, cast

from markdown_it import MarkdownIt

from vidhi.core.github import GitHubError

# A line of a PR description that closes an issue. Only a line that starts with the closing word
# counts, so "this does not fix #12" links nothing.
CLOSES = re.compile(
    r"^[ \t]*(?:[-*][ \t]+)?(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?[ \t]+#(\d+)\b",
    re.IGNORECASE | re.MULTILINE,
)
# Text between backticks on one line: the same number of backticks opens and closes it.
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)[^\n]*?(?<!`)\1(?!`)")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
# Reads a description by the CommonMark standard. The nesting limit is raised so that a closing
# line in a deeply nested list is still seen.
MARKDOWN = MarkdownIt("commonmark", {"maxNesting": 100})
# Sends one request (method, address, content) and returns GitHub's answer.
Send = Callable[[str, str, dict[str, Any] | None], dict[str, Any]]


def closing_numbers(body: str) -> tuple[int, ...]:
    """Every issue number the description closes, leaving out closing lines shown as examples in
    code or in a comment."""
    lines = re.split(r"\r\n?|\n", body)
    numbers: list[int] = []
    for token in MARKDOWN.parse(body):
        # Only text and raw HTML count. Code blocks are other kinds of token.
        if token.type not in ("inline", "html_block") or token.map is None:
            continue
        if token.type == "html_block" and token.content.lstrip().startswith("<!--"):
            continue
        start, end = token.map
        # A letter stands in for what is taken out, so the words after it do not start a line.
        text = INLINE_CODE.sub("x", "\n".join(lines[start:end]))
        numbers.extend(int(found) for found in CLOSES.findall(COMMENT.sub("x", text)))
    return tuple(dict.fromkeys(numbers))


def closed_issues(send: Send, repository: str, description: str) -> tuple[int, ...]:
    """The issues the description closes, lowest first. A number that is a PR, or that GitHub does
    not have, is left out. A PR belongs to the first of them."""
    return tuple(
        number
        for number in sorted(closing_numbers(description))
        if _is_issue(send, repository, number)
    )


def issues_closed(send: Send, repository: str, number: int) -> tuple[int, ...]:
    """The issues one PR closes, lowest first. An issue's own text closes nothing."""
    data = _read(send, repository, number)
    if data is None or "pull_request" not in data:
        return ()
    return closed_issues(send, repository, str(data.get("body") or ""))


def pulls_naming(pulls: list[dict[str, Any]], issue: int) -> list[int]:
    """The numbers of the listed PRs that have a closing line for the issue."""
    # Reading a description is slow work, so only those that name the issue are read.
    named = re.compile(rf"#0*{issue}\b")
    return [
        int(pull["number"])
        for pull in pulls
        if named.search(str(pull.get("body") or "")) and issue in closing_numbers(str(pull["body"]))
    ]


def _is_issue(send: Send, repository: str, number: int) -> bool:
    """Whether GitHub has this number and it is an issue, not a PR."""
    data = _read(send, repository, number)
    return data is not None and "pull_request" not in data


def _read(send: Send, repository: str, number: int) -> dict[str, Any] | None:
    """One issue or PR, or None when GitHub has no such number."""
    try:
        return send("GET", f"/repos/{repository}/issues/{number}", None)
    except GitHubError as error:
        # Not found, or deleted.
        if error.status in (404, 410):
            return None
        raise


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
