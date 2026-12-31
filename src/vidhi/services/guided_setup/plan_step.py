"""The step for a private repository on a plan without branch rules."""

import tempfile
from collections.abc import Mapping
from pathlib import Path

from vidhi.adapters.git_publish import GitFailed, git
from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import DONE, Found, Question, State, StepFailed
from vidhi.services.github_settings import UNPROTECTED, plan_refused
from vidhi.services.guided_setup.context import Context
from vidhi.services.history_search import Finding, search_history


class PlanStep:
    """The owner's choice when branch rules cannot work: public, unprotected or a paid plan."""

    id = "plan"
    title = "GitHub plan"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when branch rules work, listed once the owner chose to do without them."""
        if not plan_refused(self.context.gh, self.context.repository):
            return DONE
        project = self.context.project()
        if project and project.branch_rules == "off":
            return Found(State.LEFT, UNPROTECTED)
        choice = answers.get("plan", "").strip().lower()
        if choice == "private":
            return Found(State.LEFT, UNPROTECTED)
        if choice == "paid":
            return Found(State.OWNER, "Move to a paid plan on https://github.com/settings/billing.")
        if choice == "public":
            return self._public(answers)
        question = Question("plan", "Choose: public, private or paid", "private")
        return Found(
            State.ASK,
            f"{UNPROTECTED}\nMake it public, keep it private without them, or move to a paid plan.",
            (question,),
        )

    def apply(self, answers: Mapping[str, str]) -> str:
        """Make the repository public."""
        path = f"repos/{self.context.repository}"
        result = self.context.gh.api("PATCH", path, {"private": False})
        if not result.ok:
            raise StepFailed(f"GitHub refused: {reason(result)}")
        return "The repository is public."

    def _public(self, answers: Mapping[str, str]) -> Found:
        """Search every branch and tag GitHub has, then ask for a separate yes."""
        try:
            found = self._search_all()
        except (GitFailed, OSError) as error:
            return Found(State.OWNER, f"Could not search GitHub's copy: {error}")
        live = [f for f in found if answers.get(f"confirm_{f.id}") != "not live"]
        if live:
            lines = [f"Secret found: {f.kind} at {f.file} in commit {f.commit}." for f in live]
            lines.append("Replace this key first: GitHub already holds it.")
            first = live[0]
            if f"confirm_{first.id}" in answers:
                return Found(State.OWNER, "\n".join(lines))
            label = f"{first.file}: type 'not live' once it is replaced (else 'keep')"
            question = Question(f"confirm_{first.id}", label)
            return Found(State.ASK, "\n".join(lines), (question,))
        warning = (
            "Every commit, issue, pull request and run log becomes visible to anyone, and this "
            "cannot be taken back."
        )
        if answers.get("public_yes") != "yes":
            if answers.get("public_yes") == "no":
                return Found(State.OWNER, "It stays private. Run `vidhi init` to choose again.")
            question = Question("public_yes", "Show all of it to anyone? [yes/no]")
            return Found(State.ASK, warning, (question,))
        return Found(State.CAN_DO, f"{warning}\nMake {self.context.repository} public?")

    def _search_all(self) -> list[Finding]:
        """The findings in a full copy of GitHub's repository."""
        with tempfile.TemporaryDirectory(prefix="vidhi-search-") as folder:
            root = Path(folder)
            url = self.context.remote_url(self.context.repository)
            git(root, "clone", "-q", "--mirror", url, ".")
            return search_history(root, "--all")
