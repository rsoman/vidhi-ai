"""The steps for the settings on GitHub."""

from collections.abc import Iterator, Mapping

from vidhi.adapters.github_cli import AppCheckError
from vidhi.core.guided_setup import DONE, Found, State, Step, StepFailed
from vidhi.services.github_settings import (
    APP_ID_VARIABLE,
    Change,
    GitHubUnreachable,
    apply,
    plan_refused,
    planned_changes,
    variable_change,
)
from vidhi.services.guided_setup.context import APP_ID, APPROVERS, Context
from vidhi.services.guided_setup.secrets_step import SecretsStep
from vidhi.services.label_settings import label_change
from vidhi.services.metrics_settings import metrics_changes


class SettingsStep:
    """Every setting on GitHub that differs, shown together and set on one yes."""

    id = "github-settings"
    title = "GitHub settings"

    def __init__(self, context: Context, changes: list[Change]) -> None:
        """Keep the changes setup would make."""
        self.context, self.changes = context, changes

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when GitHub already has every value."""
        ready, blocked = self._pending()
        lines = [f"{c.name}\n  today: {c.today}\n  new: {c.new}" for c in ready]
        if blocked:
            lines.append("For you to put right:")
            lines += [f"  {c.name}: {c.blocked}" for c in blocked]
        if ready:
            return Found(State.CAN_DO, "\n".join(lines))
        if blocked:
            return Found(State.OWNER, "\n".join(lines))
        return DONE

    def apply(self, answers: Mapping[str, str]) -> str:
        """Set each value. A refusal says what was already set."""
        made: list[str] = []
        for change in self._pending()[0]:
            try:
                refused = apply(self.context.gh, change)
            except KeyboardInterrupt:
                done = ", ".join(made) or "nothing"
                raise KeyboardInterrupt(f"Set before you stopped: {done}.") from None
            if refused:
                done = ", ".join(made) or "nothing"
                raise StepFailed(f"Set: {done}.\nGitHub refused {change.name}: {refused}")
            made.append(change.name)
        return f"Set: {', '.join(made)}."

    def _pending(self) -> tuple[list[Change], list[Change]]:
        """The changes setup can make now, and those only the owner can unblock."""
        open_ones = [c for c in self.changes if not c.done]
        ready = [c for c in open_ones if not c.blocked]
        return ready, [c for c in open_ones if c.blocked]


def github_steps(context: Context) -> Iterator[Step]:
    """One step for all the settings on GitHub, then the secrets."""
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
    changes.insert(
        2, variable_change(context.gh, repository, APP_ID_VARIABLE, saved.get(APP_ID, ""))
    )
    changes += [*metrics_changes(context.gh, repository), label_change(context.gh, repository)]
    # What the plan does not offer for a private repository is left out.
    if plan_refused(context.gh, repository):
        changes = [c for c in changes if not c.name.startswith(("ruleset", "environment"))]
    yield SettingsStep(context, changes)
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
