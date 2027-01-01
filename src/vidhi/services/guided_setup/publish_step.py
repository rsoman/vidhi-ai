"""The step that creates the GitHub repository and pushes the code, after the secret search."""

import re
from collections.abc import Mapping
from typing import Any, cast

from vidhi.adapters.git_publish import GitFailed, git
from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import DONE, Found, Question, State, StepFailed
from vidhi.services.guided_setup.context import NOT_FOUND, Context
from vidhi.services.guided_setup.publisher import Publisher
from vidhi.services.guided_setup.secret_check import SecretCheck

NAME = re.compile(r"(?:[A-Za-z0-9-]+/)?[A-Za-z0-9_.-]+")
NO_COMMITS = 409


class PublishStep:
    """The repository on GitHub, holding the current branch."""

    id = "publish"
    title = "repository on GitHub"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context
        self.secrets, self.publisher = SecretCheck(context), Publisher(context)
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
            return self._searched(self.publisher.full_name(repository), answers)
        except (GitFailed, OSError) as error:
            return Found(State.OWNER, f"Could not search the folder: {error}")

    def _searched(self, repository: str, answers: Mapping[str, str]) -> Found:
        """Search what would be pushed, then ask what is still open or show the summary."""
        self.head = self._head()
        self.tree, found = self.secrets.search(self.head)
        question = self.secrets.open_question(found, answers)
        if question:
            return question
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
        try:
            head = self._head()
            if not head:
                head = self.publisher.first_commit(self.tree)
            elif head != self.head:
                raise StepFailed("There is a new commit since the search. Nothing was pushed.")
            return self.publisher.publish(head, answers)
        except GitFailed as error:
            raise StepFailed(
                f"Git could not do it: {error}\nPut it right and run `vidhi init` again."
            ) from error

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
            full = self.publisher.full_name(repository)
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

    def _head(self) -> str:
        """The current commit, or "" when there is none."""
        try:
            return git(self.context.root, "rev-parse", "--verify", "-q", "HEAD").strip()
        except GitFailed:
            return ""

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
            # The id changes with any file, so a yes counts only for these contents.
            files = f"{_plural(waiting, 'file')} (contents {self.tree[:10]})"
            lines.append(f"{files} will be committed, then pushed as {branch}.")
        lines.append("A push cannot be taken back.")
        visibility = "public" if public else "private"
        lines.append(f"Create the {visibility} GitHub repository {repository} and push?")
        return "\n".join(lines)


def _plural(count: int, word: str) -> str:
    """A number with its word."""
    return f"{count} {word}" + ("" if count == 1 else "s")
