"""The team's GitHub work: read, search, comment, push, open a pull request and label it."""

import json
import subprocess
from pathlib import Path

from vidhi.adapters.git_branch import current_branch, default_branch, push_branch
from vidhi.core.github import TeamGitHub
from vidhi.core.outcome import Outcome
from vidhi.core.team_github import TEAM_LABELS, read_refusal, search_refusal, short_path

# How every record the harness keeps in a comment begins.
HARNESS_RECORD = "<!-- harness-"
# Branches that are never pushed to, whatever the repository calls its default.
NEVER_PUSHED = ("main", "master")


def read(github: TeamGitHub, path: str, *, diff: bool = False) -> Outcome:
    """Show one thing of the repository as JSON, every page of a list, or a PR's changes."""
    refusal = read_refusal(path, github.repository)
    if refusal:
        return _refused(refusal)
    short = short_path(path, github.repository)
    full = f"/repos/{github.repository}/{short}"
    if diff:
        return _said(github.diff(full))
    listed = short.endswith(("/comments", "/files", "/reviews")) and "issues/comments/" not in short
    found = github.pages(full) if listed else github.get(full)
    return _said(json.dumps(found, indent=1))


def search(github: TeamGitHub, words: str) -> Outcome:
    """Show the issues and pull requests of the repository that match the words."""
    refusal = search_refusal(words)
    if refusal:
        return _refused(refusal)
    query = {"q": f"repo:{github.repository} {words}", "per_page": "30"}
    return _said(json.dumps(github.get("/search/issues", query), indent=1))


def comment(github: TeamGitHub, number: int, body: str) -> Outcome:
    """Post a comment on an issue or pull request."""
    if not body.strip():
        return _refused("Give the comment's text on standard input.")
    return _said(f"Posted comment {github.create_comment(number, body)} on #{number}.")


def edit_comment(github: TeamGitHub, comment_id: int, body: str, *, own: str) -> Outcome:
    """Replace the text of a comment the team wrote, other than the harness's records."""
    if not body.strip():
        return _refused("Give the comment's new text on standard input.")
    found = github.comment(comment_id)
    if found.author != own or found.body.lstrip().startswith(HARNESS_RECORD):
        return _refused("Only the team's own comments can be changed, and no harness record.")
    github.update_comment(comment_id, body)
    return _said(f"Changed comment {comment_id}.")


def push(root: Path) -> Outcome:
    """Push the current branch, never to the default branch and never by force."""
    try:
        branch = current_branch(root)
        if not branch:
            return _refused("Not pushed: check out a branch first.")
        if branch in (*NEVER_PUSHED, default_branch(root)):
            return _refused(f"Not pushed: {branch} is never pushed to by the team.")
        push_branch(root, branch)
    except subprocess.CalledProcessError as error:
        return _refused(f"Not pushed: {str(error.stderr).strip()}")
    return _said(f"Pushed {branch}.")


def open_pull(github: TeamGitHub, root: Path, title: str, body: str, labels: list[str]) -> Outcome:
    """Open a draft pull request for the current branch, with the given labels."""
    for name in labels:
        if name not in TEAM_LABELS:
            return _refused(_label_refusal(name))
    try:
        head, base = current_branch(root), default_branch(root)
    except subprocess.CalledProcessError as error:
        return _refused(f"Not opened: {str(error.stderr).strip()}")
    if not head or head == base:
        return _refused("Not opened: check out the branch with the work first.")
    number = github.create_pull(title, body, head, base)
    if labels:
        github.add_labels(number, labels)
    return _said(f"Opened draft pull request #{number}.")


def describe(github: TeamGitHub, number: int, body: str) -> Outcome:
    """Replace a pull request's description."""
    if not body.strip():
        return _refused("Give the description on standard input.")
    github.edit_pull(number, body)
    return _said(f"Changed the description of #{number}.")


def label(github: TeamGitHub, number: int, name: str, *, remove: bool) -> Outcome:
    """Put a label on an issue or pull request, or take it off."""
    if name not in TEAM_LABELS:
        return _refused(_label_refusal(name))
    if remove:
        github.remove_label(number, name)
        return _said(f"Took {name} off #{number}.")
    github.add_labels(number, [name])
    return _said(f"Labelled #{number} {name}.")


def _label_refusal(name: str) -> str:
    """The words for a label the team may not set."""
    return f"The team does not set the label {name}. It may set: {', '.join(TEAM_LABELS)}."


def _said(text: str) -> Outcome:
    """A successful result with one text to show."""
    outcome = Outcome()
    outcome.say(text)
    return outcome


def _refused(text: str) -> Outcome:
    """A result that says why nothing was done."""
    outcome = Outcome(code=1)
    outcome.warn(text)
    return outcome
