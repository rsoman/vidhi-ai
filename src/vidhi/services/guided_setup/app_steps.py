"""The steps for the team's own agent App."""

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.github_cli import AppCheckError
from vidhi.core.guided_setup import DONE, Found, Question, State, Step, StepFailed
from vidhi.services.guided_setup.context import APP_ID, APPROVERS, KEY_FILE, Context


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
        given = {name: _clean(name, answers.get(_KEYS[name], "")) for name in missing}
        wrong = [name for name in missing if given[name] and not self._ok(name, given)]
        if wrong or not all(given.values()):
            return self._ask(missing, wrong)
        lines = [f"  {name} = {given[name]}" for name in missing]
        return Found(State.CAN_DO, "Set for your user on this computer:\n" + "\n".join(lines))

    def apply(self, answers: Mapping[str, str]) -> str:
        """Save each value that was missing."""
        saved = self.context.saved()
        for name, key in _KEYS.items():
            value = _clean(name, answers.get(key, ""))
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
        path = Path(value)
        try:
            inside = path.resolve().is_relative_to(self.context.root.resolve())
            return not inside and "PRIVATE KEY" in path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return False


def _clean(name: str, value: str) -> str:
    """The answer as it is saved. A key's path is written in full, without quotes around it."""
    value = value.strip()
    if name != KEY_FILE or not value or "-----" in value:
        return value
    path = Path(value.strip("\"'"))
    try:
        return str(path.expanduser().resolve())
    except (OSError, RuntimeError):
        return value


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
