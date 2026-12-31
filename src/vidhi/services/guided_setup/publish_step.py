"""The step that creates the GitHub repository and pushes the code, after the secret search."""

import re
import subprocess
from collections.abc import Mapping
from typing import Any, cast

from vidhi.adapters.git_publish import GitFailed, git, push
from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import DONE, Found, Question, State, StepFailed
from vidhi.services.guided_setup.context import NOT_FOUND, Context
from vidhi.services.history_search import (
    Finding,
    new_folder_tree,
    search_history,
    search_new_folder,
)

NAME = re.compile(r"(?:[A-Za-z0-9-]+/)?[A-Za-z0-9_.-]+")
NOT_LIVE = "not live"
NO_COMMITS = 409


class PublishStep:
    """The repository on GitHub, holding the current branch."""

    id = "publish"
    title = "repository on GitHub"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context
        # The commit, or the tree before a first commit, that was searched and shown; only this
        # one is pushed.
        self.head = ""
        self.tree = ""

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when GitHub holds the code. Else the name, the findings and the summary."""
        problem = self._on_github()
        if problem is None:
            return DONE
        if problem:
            return Found(State.OWNER, problem)
        repository = self.context.repository or answers.get("name", "").strip()
        asked = self._ask_name(repository, answers)
        if asked:
            return asked
        try:
            return self._searched(self._full_name(repository), answers)
        except (GitFailed, subprocess.CalledProcessError) as error:
            return Found(State.OWNER, f"Git could not read the folder: {error}")

    def _searched(self, repository: str, answers: Mapping[str, str]) -> Found:
        """Search what would be pushed, then ask what is still open or show the summary."""
        self.head = self._head()
        found = self._search()
        open_ones = [f for f in found if answers.get(f"confirm_{f.id}") != NOT_LIVE]
        if open_ones:
            return self._findings(open_ones, answers)
        public = self._public(repository, answers)
        if public and answers.get("public_yes", "") not in ("yes", "no"):
            question = Question("public_yes", "Show every commit to anyone? [yes/no]")
            text = (
                "A public repository shows every commit to anyone, and this cannot be taken back."
            )
            return Found(State.ASK, text, (question,))
        if public and answers.get("public_yes") != "yes":
            if self._exists(repository) is None:
                return Found(State.CAN_DO, self._summary(repository, False))
            return Found(State.OWNER, f"{repository} is public, so nothing is pushed to it.")
        return Found(State.CAN_DO, self._summary(repository, public))

    def _exists(self, repository: str) -> dict[str, Any] | None:
        """What GitHub says about the repository, or None when there is none."""
        result = self.context.gh.api("GET", f"repos/{repository}")
        return cast(dict[str, Any], result.data) if result.ok else None

    def _public(self, repository: str, answers: Mapping[str, str]) -> bool:
        """Whether the push would show the code to anyone. For a repository that exists GitHub
        says so, whatever was answered."""
        existing = self._exists(repository)
        if existing is not None:
            return not existing.get("private", False)
        return answers.get("visibility", "private").strip().lower() == "public"

    def apply(self, answers: Mapping[str, str]) -> str:
        """Commit if there is none yet, create the repository and push what was searched."""
        root = self.context.root
        try:
            head = self._head()
            if not head:
                head = self._first_commit()
            elif head != self.head:
                raise StepFailed("There is a new commit since the search. Nothing was pushed.")
            repository = self._create(answers)
            url = f"https://github.com/{repository}.git"
            verb = "set-url" if "origin" in git(root, "remote").split() else "add"
            git(root, "remote", verb, "origin", url)
            branch = git(root, "branch", "--show-current").strip() or "main"
            push(root, self.context.remote_url(repository), head, branch)
        except GitFailed as error:
            raise StepFailed(
                f"Git could not do it: {error}\nPut it right and run `vidhi init` again."
            ) from error
        return f"Pushed to https://github.com/{repository}."

    def _on_github(self) -> str | None:
        """None when GitHub holds commits, "" when they are still to be pushed, else why it
        cannot be told."""
        repository = self.context.repository
        if not repository:
            return ""
        repo = self.context.gh.api("GET", f"repos/{repository}")
        if not repo.ok and repo.status != NOT_FOUND:
            return f"Could not read {repository}: {reason(repo)}"
        result = self.context.gh.api("GET", f"repos/{repository}/commits?per_page=1")
        if result.ok:
            return None
        if result.status in (NOT_FOUND, NO_COMMITS):
            return ""
        return f"Could not read {repository}: {reason(result)}"

    def _ask_name(self, repository: str, answers: Mapping[str, str]) -> Found | None:
        """Ask for the name and who may see it, or say why the name cannot be used."""
        if self.context.repository:
            return None
        text = "The code is not on GitHub yet."
        if repository and NAME.fullmatch(repository):
            full = self._full_name(repository)
            existing = self.context.gh.api("GET", f"repos/{full}/commits?per_page=1")
            if not existing.ok and "visibility" in answers:
                return None
            if existing.ok:
                text = f"GitHub refused the name `{repository}`: it already exists. Choose another."
        elif repository:
            text = f"`{repository}` is not a repository name."
        questions = (
            Question("name", "Name of the new GitHub repository"),
            Question("visibility", "Repository: private or public", "private"),
        )
        return Found(State.ASK, text, questions)

    def _full_name(self, name: str) -> str:
        """owner/name, with the signed-in person as owner when none is given."""
        if "/" in name:
            return name
        user = self.context.gh.api("GET", "user")
        data = cast(dict[str, Any], user.data) if user.ok else {}
        return f"{data.get('login', '')}/{name}"

    def _head(self) -> str:
        """The current commit, or "" when there is none."""
        try:
            return git(self.context.root, "rev-parse", "--verify", "-q", "HEAD").strip()
        except GitFailed:
            return ""

    def _search(self) -> list[Finding]:
        """The findings in what would be pushed."""
        if self.head:
            return search_history(self.context.root)
        self.tree = new_folder_tree(self.context.root)
        return search_new_folder(self.context.root, self.tree)

    def _first_commit(self) -> str:
        """Commit exactly the tree that was searched."""
        root = self.context.root
        commit = git(root, "commit-tree", self.tree, "-m", "First commit").strip()
        git(root, "update-ref", "HEAD", commit)
        git(root, "read-tree", "HEAD")
        return commit

    def _findings(self, found: list[Finding], answers: Mapping[str, str]) -> Found:
        """Name every finding. Ask about the first one that has no answer yet."""
        lines = [
            f"Secret found: {f.kind} at {f.file} line {f.line} in commit {f.commit}." for f in found
        ]
        lines.append(
            "Nothing was pushed. Remove it from the history, or confirm it is not a live key."
        )
        unanswered = [f for f in found if f"confirm_{f.id}" not in answers]
        if not unanswered:
            lines.append("Then run `vidhi init` again.")
            return Found(State.OWNER, "\n".join(lines))
        first = unanswered[0]
        label = (
            f"{first.file} line {first.line}: type '{NOT_LIVE}' only if it is not a live key "
            "(else 'keep')"
        )
        return Found(State.ASK, "\n".join(lines), (Question(f"confirm_{first.id}", label),))

    def _summary(self, repository: str, public: bool) -> str:
        """What goes to GitHub and what stays, before the yes."""
        root = self.context.root
        branch = git(root, "branch", "--show-current").strip() or "main"
        lines = ["The search finds only some kinds of secret."]
        waiting = len(git(root, "status", "--porcelain", "-uall").splitlines())
        if self.head:
            count = int(git(root, "rev-list", "--count", "HEAD"))
            lines.append(
                f"Ready to push branch {branch}, {_plural(count, 'commit')} ({self.head[:10]})."
            )
            others = [
                b for b in git(root, "branch", "--format=%(refname:short)").split() if b != branch
            ]
            stays = [f"branch {name}" for name in others]
            if waiting:
                stays.append(_plural(waiting, "uncommitted file"))
            if stays:
                lines.append(f"Not pushed: {', '.join(stays)}.")
        else:
            lines.append(f"{_plural(waiting, 'file')} will be committed, then pushed as {branch}.")
        lines.append("A push cannot be taken back.")
        visibility = "public" if public else "private"
        lines.append(f"Create the {visibility} GitHub repository {repository} and push?")
        return "\n".join(lines)

    def _create(self, answers: Mapping[str, str]) -> str:
        """Create the repository, or take the one already named by the remote or an empty one."""
        gh = self.context.gh
        repository = self.context.repository or self._full_name(answers.get("name", "").strip())
        if gh.api("GET", f"repos/{repository}").ok:
            return repository
        owner, name = repository.split("/", 1)
        user = self.context.gh.api("GET", "user")
        login = str(cast(dict[str, Any], user.data).get("login", "")) if user.ok else ""
        path = "user/repos" if owner.lower() == login.lower() else f"orgs/{owner}/repos"
        public = answers.get("visibility") == "public" and answers.get("public_yes") == "yes"
        made = gh.api("POST", path, {"name": name, "private": not public})
        if not made.ok:
            raise StepFailed(f"GitHub refused the name `{name}`: {reason(made)}. Choose another.")
        return repository


def _plural(count: int, word: str) -> str:
    """A number with its word."""
    return f"{count} {word}" + ("" if count == 1 else "s")
