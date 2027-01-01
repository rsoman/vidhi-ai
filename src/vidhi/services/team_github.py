"""The team's GitHub work: read, search, comment, push, open a pull request and label it."""

import json
import subprocess
from pathlib import Path

from vidhi.adapters.git_branch import current_branch, push_addresses, push_branch
from vidhi.config.env import approvers, environment, step_branch, trusted_accounts
from vidhi.core.context import PrContext
from vidhi.core.github import GitHub, GitHubError, TeamGitHub
from vidhi.core.outcome import Outcome
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.team_github import (
    TEAM_LABELS,
    read_refusal,
    search_refusal,
    short_path,
    text_refusal,
)
from vidhi.services import plan_lock
from vidhi.services.questions import open_spec_questions

# Labels that mean the work waits for the owner, who alone takes them off.
HOLDS = ("ai:needs-human", "ai:needs-spec")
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
    if short.endswith("/check-runs"):
        return _said(json.dumps(_every_check(github, full), indent=1))
    listed = short in ("labels", "milestones") or (
        short.endswith(("/comments", "/commits", "/events", "/files", "/reviews"))
        and "issues/comments/" not in short
    )
    found = github.pages(full) if listed else github.get(full)
    return _said(json.dumps(found, indent=1))


def _every_check(github: TeamGitHub, path: str) -> dict[str, object]:
    """All the check runs of a commit, which GitHub gives at most a hundred at a time."""
    runs: list[object] = []
    page = 1
    while True:
        answer = github.get(path, {"per_page": "100", "page": str(page)})
        runs += answer["check_runs"]
        if len(runs) >= answer["total_count"] or not answer["check_runs"]:
            return {"total_count": answer["total_count"], "check_runs": runs}
        page += 1


def search(github: TeamGitHub, words: str) -> Outcome:
    """Show the issues and pull requests of the repository that match the words."""
    refusal = search_refusal(words)
    if refusal:
        return _refused(refusal)
    query = {"q": f"repo:{github.repository} {words}", "per_page": "30"}
    found = github.get("/search/issues", query)["items"]
    here = f"/repos/{github.repository}".lower()
    mine = [item for item in found if str(item["repository_url"]).lower().endswith(here)]
    return _said(json.dumps(mine, indent=1))


def comment(github: TeamGitHub, number: int, body: str) -> Outcome:
    """Post a comment on an issue or pull request."""
    refusal = _empty_or_refused(body, "Give the comment's text on standard input.")
    if refusal:
        return _refused(refusal)
    return _said(f"Posted comment {github.create_comment(number, body)} on #{number}.")


def review_comment(github: TeamGitHub, number: int, path: str, line: int, body: str) -> Outcome:
    """Comment on one line of a pull request's changes."""
    refusal = _empty_or_refused(body, "Give the comment's text on standard input.")
    if refusal:
        return _refused(refusal)
    github.create_review_comment(number, path, line, body)
    return _said(f"Commented on {path} line {line} of #{number}.")


def edit_comment(github: TeamGitHub, comment_id: int, body: str, *, own: str) -> Outcome:
    """Replace the text of a comment the team wrote, other than the harness's records."""
    refusal = _empty_or_refused(body, "Give the comment's new text on standard input.")
    if refusal:
        return _refused(refusal)
    found = github.comment(comment_id)
    # Signed in as a person, the team cannot tell its own comments from theirs.
    if not own.endswith("[bot]") or found.author != own or text_refusal(found.body):
        return _refused("Only the team's own comments can be changed, and no harness record.")
    github.update_comment(comment_id, body)
    return _said(f"Changed comment {comment_id}.")


def push(github: TeamGitHub, root: Path) -> Outcome:
    """Push the current branch of the project's repository, never to the default branch."""
    try:
        branch, source = _branch(root)
        if not branch:
            return _refused("Not pushed: check out a branch first.")
        default = github.default_branch()
        if not default or branch in (*NEVER_PUSHED, default):
            return _refused(f"Not pushed: {branch} is never pushed to by the team.")
        ours = f"/{github.repository}".lower()
        for address in push_addresses(root):
            if (
                not address.lower()
                .rstrip("/")
                .removesuffix(".git")
                .replace(":", "/")
                .endswith(ours)
            ):
                return _refused("Not pushed: origin does not push to the project's repository.")
        refusal = plan_lock.refusal(root, environment())
        if refusal:
            return _refused(refusal)
        push_branch(root, branch, source)
    except subprocess.CalledProcessError as error:
        return _refused(f"Not pushed: {str(error.stderr).strip()}")
    return _said(f"Pushed {branch}.")


def open_pull(github: TeamGitHub, root: Path, title: str, body: str, labels: list[str]) -> Outcome:
    """Open a draft pull request for the current branch, with the given labels."""
    for name in labels:
        if name not in TEAM_LABELS:
            return _refused(_label_refusal(name))
    refusal = text_refusal(title) or text_refusal(body)
    if refusal:
        return _refused(refusal)
    try:
        head, _ = _branch(root)
    except subprocess.CalledProcessError as error:
        return _refused(f"Not opened: {str(error.stderr).strip()}")
    base = github.default_branch()
    if not head or not base or head == base:
        return _refused("Not opened: check out the branch with the work first.")
    waiting = _unanswered(github, root, body)
    if waiting:
        return _refused(f"Not opened: {waiting}")
    number = github.create_pull(title, body, head, base)
    if labels:
        try:
            github.add_labels(number, labels)
        except GitHubError as error:
            return _refused(f"Opened #{number}, but could not label it: {error}")
    return _said(f"Opened draft pull request #{number}.")


def _unanswered(github: TeamGitHub, root: Path, body: str) -> str:
    """Why no pull request may be opened: a spec question on an issue it closes is open."""
    if not (root / ".harness" / "project.toml").is_file():
        return ""
    try:
        project = load_project(root)
    except ProjectConfigError as error:
        return str(error)
    trusted = trusted_accounts(project)
    context = PrContext[GitHub](project, github, approvers(project), trusted)
    for issue in github.issues_in(body):
        for number in open_spec_questions(context, issue):
            return f"question {number} on issue {issue} is still open."
    return ""


def describe(github: TeamGitHub, root: Path, number: int, body: str) -> Outcome:
    """Replace the description of the current branch's pull request."""
    refusal = _empty_or_refused(body, "Give the description on standard input.")
    if refusal:
        return _refused(refusal)
    pull = github.pull_request(number)
    try:
        branch, _ = _branch(root)
    except subprocess.CalledProcessError as error:
        return _refused(f"Not changed: {str(error.stderr).strip()}")
    ours = pull.head_repo.lower() == github.repository.lower()
    if not branch or pull.head_ref != branch or not ours:
        return _refused(f"Not changed: #{number} is not the pull request of this branch.")
    github.edit_pull(number, body)
    return _said(f"Changed the description of #{number}.")


def _branch(root: Path) -> tuple[str, str]:
    """The branch the work is on, and what to push to it when that is not the branch itself."""
    named = step_branch()
    return (named, "HEAD") if named else (current_branch(root), "")


def label(github: TeamGitHub, number: int, name: str, *, remove: bool) -> Outcome:
    """Put a label on an issue or pull request, or take it off."""
    if name not in TEAM_LABELS:
        return _refused(_label_refusal(name))
    if remove and name in HOLDS:
        return _refused(f"Only the owner takes {name} off.")
    if remove:
        github.remove_label(number, name)
        return _said(f"Took {name} off #{number}.")
    github.add_labels(number, [name])
    return _said(f"Labelled #{number} {name}.")


def _label_refusal(name: str) -> str:
    """The words for a label the team may not set."""
    return f"The team does not set the label {name}. It may set: {', '.join(TEAM_LABELS)}."


def _empty_or_refused(text: str, empty: str) -> str:
    """Why a text may not be posted: it is empty, or holds what the team may not write."""
    return text_refusal(text) if text.strip() else empty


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
