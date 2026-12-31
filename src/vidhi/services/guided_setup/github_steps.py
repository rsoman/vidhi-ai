"""The steps for the agent App and the settings on GitHub."""

import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.github_cli import AppCheckError, reason
from vidhi.core.guided_setup import DONE, Found, Question, State, Step, StepFailed
from vidhi.services.github_settings import (
    APP_ID_VARIABLE,
    SIGN_IN_SECRETS,
    Change,
    GitHubUnreachable,
    app_id_change,
    apply,
    planned_changes,
)
from vidhi.services.guided_setup.context import APP_ID, APPROVERS, KEY_FILE, Context
from vidhi.services.label_settings import label_change
from vidhi.services.metrics_settings import metrics_changes

# What GitHub says when the plan has no branch rules for a private repository.
PLAN_REFUSAL = "Upgrade to GitHub"
NO_BRANCH_RULES = (
    "Branch rules do not work on this private repository on your GitHub plan, so changes can "
    "reach the default branch without the required checks."
)
SIGN_IN_CHOICES = {"subscription": "CLAUDE_CODE_OAUTH_TOKEN", "api-key": "ANTHROPIC_API_KEY"}


class AppValuesStep:
    """The key file, App ID and approvers, kept on the computer."""

    id = "app-values"
    title = "agent App key, App ID and approver"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when the computer holds a usable value for each. Else ask, then show them."""
        saved = self.context.saved()
        missing = [name for name in (KEY_FILE, APP_ID, APPROVERS) if not self._ok(name, saved)]
        if not missing:
            return DONE
        given = {name: answers.get(_KEYS[name], "").strip() for name in missing}
        wrong = [name for name in missing if given[name] and not self._ok(name, given)]
        if wrong or not all(given.values()):
            return self._ask(missing, wrong)
        lines = [f"  {name} = {given[name]}" for name in missing]
        return Found(State.CAN_DO, "Set for your user on this computer:\n" + "\n".join(lines))

    def apply(self, answers: Mapping[str, str]) -> str:
        """Save each value that was missing."""
        saved = self.context.saved()
        for name, key in _KEYS.items():
            value = answers.get(key, "").strip()
            if not self._ok(name, saved) and self._ok(name, {name: value}):
                try:
                    self.context.computer.set_variable(name, value)
                except OSError as error:
                    raise StepFailed(f"Could not save {name}: {error}") from error
        return "Saved."

    def _ask(self, missing: list[str], wrong: list[str]) -> Found:
        """The questions for what is missing, and what was wrong with an answer."""
        guide = self.context.guide("step-2-create-your-own-agent-app")
        text = (
            f"The team works under your own GitHub App. If you have none, create it: {guide}\n"
            "Keep its key file in a folder outside every repository."
        )
        for name in wrong:
            # The answer is not repeated, in case a key itself was pasted.
            text += f"\nThat is not a usable value for {name}. {_HINTS[name]}"
        login = self.context.gh.api("GET", "user")
        owner = str(cast(dict[str, Any], login.data).get("login", "")) if login.ok else ""
        defaults = {APPROVERS: owner or None}
        questions = tuple(
            Question(_KEYS[name], _LABELS[name], defaults.get(name)) for name in missing
        )
        return Found(State.ASK, text, questions)

    def _ok(self, name: str, values: Mapping[str, str]) -> bool:
        """Whether a value can be used."""
        value = values.get(name, "").strip()
        if name == APP_ID:
            return value.isdigit()
        if name == APPROVERS:
            return bool(re.fullmatch(r"[A-Za-z0-9-]+(\s*,\s*[A-Za-z0-9-]+)*", value))
        if not value or "-----" in value:
            return False
        path = Path(value).expanduser()
        inside = path.resolve().is_relative_to(self.context.root.resolve())
        try:
            return not inside and "PRIVATE KEY" in path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return False


_KEYS = {KEY_FILE: "key_file", APP_ID: "app_id", APPROVERS: "approvers"}
_LABELS = {
    KEY_FILE: "Full path of the App's key file (.pem)",
    APP_ID: "App ID",
    APPROVERS: "Approvers (GitHub logins)",
}
_HINTS = {
    KEY_FILE: "Give the path of the .pem file, outside this folder, not its contents.",
    APP_ID: "The App ID is a number on the App's page.",
    APPROVERS: "Give GitHub logins, comma-separated.",
}


class InstalledStep:
    """The agent App installed on the repository."""

    id = "app-installed"
    title = "agent App installed"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Sign in with the saved key and ask GitHub."""
        try:
            self.context.app_slug(self.context.repository, self.context.saved())
        except AppCheckError as error:
            return Found(
                State.OWNER,
                f"{error}\nInstall the App on {self.context.repository} only, from "
                "https://github.com/settings/apps (Install App).",
            )
        return DONE

    def apply(self, answers: Mapping[str, str]) -> str:
        """Only the owner can install an App."""
        return ""


def app_steps(context: Context) -> list[Step]:
    """The agent App's steps in order."""
    return [AppValuesStep(context), InstalledStep(context)]


class ChangeStep:
    """One change to a setting on GitHub."""

    def __init__(self, context: Context, change: Change) -> None:
        """Keep the change setup would make."""
        self.context, self.change = context, change
        self.id = f"github:{change.name}"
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


class SecretsStep:
    """The secrets only the owner adds."""

    id = "secrets"
    title = "secrets"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Check by name. Values are never read, set or shown."""
        repository = self.context.repository
        result = self.context.gh.api("GET", f"repos/{repository}/actions/secrets")
        if not result.ok:
            return Found(State.OWNER, f"Could not read the secrets' names: {reason(result)}")
        data = cast(dict[str, Any], result.data)
        names = {str(item["name"]) for item in data.get("secrets", [])}
        signed = [name for name in SIGN_IN_SECRETS if name in names]
        if len(signed) > 1:
            return Found(State.OWNER, f"Remove one of the secrets {' and '.join(signed)}.")
        key_missing = "VIDHI_AGENT_KEY" not in names
        if signed and not key_missing:
            return DONE
        kind = answers.get("sign_in", "")
        if not signed and kind not in SIGN_IN_CHOICES:
            question = Question(
                "sign_in", "Claude on GitHub: subscription or api-key", "subscription"
            )
            return Found(
                State.ASK,
                "How does Claude sign in on GitHub: a Claude subscription or an API key?",
                (question,),
            )
        return Found(State.OWNER, self._how(key_missing, "" if signed else kind))

    def apply(self, answers: Mapping[str, str]) -> str:
        """Only the owner adds a secret."""
        return ""

    def _how(self, key_missing: bool, kind: str) -> str:
        """The exact commands, for the owner's own terminal."""
        lines = [
            "Add these in your own terminal, never in a chat. You can also use "
            f"https://github.com/{self.context.repository}/settings/secrets/actions"
        ]
        if key_missing:
            key = self.context.saved().get(KEY_FILE, "<path of the .pem>")
            lines.append(f'  gh secret set VIDHI_AGENT_KEY < "{key}"')
        if kind == "subscription":
            lines.append("  claude setup-token    (it prints your token; keep it to yourself)")
            lines.append(f"  gh secret set {SIGN_IN_CHOICES[kind]}    (paste the token)")
        if kind == "api-key":
            lines.append(f"  gh secret set {SIGN_IN_CHOICES[kind]}    (paste the key)")
        return "\n".join(lines)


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
