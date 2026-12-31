"""The steps for the settings on GitHub."""

import re
from collections.abc import Iterator, Mapping

from vidhi.adapters.github_cli import AppCheckError, reason
from vidhi.core.guided_setup import DONE, Found, State, Step, StepFailed
from vidhi.services.github_settings import (
    APP_ID_VARIABLE,
    Change,
    GitHubUnreachable,
    app_id_change,
    apply,
    planned_changes,
)
from vidhi.services.guided_setup.context import APP_ID, APPROVERS, Context
from vidhi.services.guided_setup.secrets_step import SecretsStep
from vidhi.services.label_settings import label_change
from vidhi.services.metrics_settings import metrics_changes

# What GitHub says when the plan has no branch rules for a private repository.
PLAN_REFUSAL = "Upgrade to GitHub"
NO_BRANCH_RULES = (
    "Branch rules do not work on this private repository on your GitHub plan, so changes can "
    "reach the default branch without the required checks."
)


class ChangeStep:
    """One change to a setting on GitHub."""

    def __init__(self, context: Context, change: Change) -> None:
        """Keep the change setup would make."""
        self.context, self.change = context, change
        # No spaces, so the name can be passed to a command as it is.
        self.id = "github-" + re.sub(r"[^A-Za-z0-9_]+", "-", change.name).strip("-")
        self.title = change.name

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when GitHub already has the value."""
        change = self.change
        if change.done:
            return DONE
        if change.name.startswith("ruleset") and self._plan_has_no_rules():
            return Found(State.LEFT, NO_BRANCH_RULES)
        if change.blocked:
            return Found(State.OWNER, f"{change.name}: {change.blocked}")
        return Found(State.CAN_DO, f"{change.name}\n  today: {change.today}\n  new: {change.new}")

    def apply(self, answers: Mapping[str, str]) -> str:
        """Make the change on GitHub."""
        refusal = apply(self.context.gh, self.change)
        if refusal:
            raise StepFailed(f"GitHub refused {self.change.name}: {refusal}")
        return f"Set: {self.change.name}."

    def _plan_has_no_rules(self) -> bool:
        """Whether GitHub refuses branch rules here because of the plan."""
        result = self.context.gh.api("GET", f"repos/{self.context.repository}/rulesets")
        return not result.ok and PLAN_REFUSAL in reason(result)


def github_steps(context: Context) -> Iterator[Step]:
    """One step for each setting that setup can make, then the secrets."""
    project = context.project()
    if project is None:
        return
    saved = context.saved()
    repository = context.repository
    try:
        changes = planned_changes(
            context.gh,
            repository,
            owner_variable=project.owner_variable,
            approvers=tuple(a.strip() for a in saved.get(APPROVERS, "").split(",") if a.strip()),
            agent_slug=context.app_slug(repository, saved),
            project_checks=project.required_checks,
        )
    except (GitHubUnreachable, AppCheckError) as error:
        yield _Stop(f"Could not read {repository} on GitHub: {error}")
        return
    changes.insert(2, app_id_change(context.gh, repository, APP_ID_VARIABLE, saved.get(APP_ID, "")))
    changes += [*metrics_changes(context.gh, repository), label_change(context.gh, repository)]
    for change in changes:
        yield ChangeStep(context, change)
    yield SecretsStep(context)


class _Stop:
    """Holds setup when GitHub cannot be read."""

    id = "github"
    title = "GitHub settings"

    def __init__(self, problem: str) -> None:
        """Keep what went wrong."""
        self.problem = problem

    def look(self, answers: Mapping[str, str]) -> Found:
        """Say what went wrong."""
        return Found(State.OWNER, self.problem)

    def apply(self, answers: Mapping[str, str]) -> str:
        """Nothing can be made."""
        return ""
