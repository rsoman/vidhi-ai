"""The agent App's steps in order, with the approvers and the check of the installation."""

import re
from collections.abc import Mapping
from typing import Any, cast

from vidhi.adapters.app_token import AppTokenError
from vidhi.core.agent_app import lacking
from vidhi.core.guided_setup import DONE, Found, Question, State, Step, StepFailed
from vidhi.services.guided_setup.app_step import AgentAppStep
from vidhi.services.guided_setup.context import APPROVERS, Context


class ApproversStep:
    """Who approves the team's work, kept on the computer."""

    id = "approvers"
    title = "approvers"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when the computer holds logins. Else ask, then show them."""
        if _are_logins(self.context.saved().get(APPROVERS, "")):
            return DONE
        given = answers.get("approvers", "").strip()
        if _are_logins(given):
            return Found(State.CAN_DO, f"Set for your user on this computer: {APPROVERS} = {given}")
        login = self.context.gh.api("GET", "user")
        owner = str(cast(dict[str, Any], login.data).get("login", "")) if login.ok else ""
        text = "Who approves the team's work on GitHub?"
        if given:
            text += "\nGive GitHub logins, comma-separated."
        question = Question("approvers", "Approvers (GitHub logins)", owner or None)
        return Found(State.ASK, text, (question,))

    def apply(self, answers: Mapping[str, str]) -> str:
        """Save the logins."""
        try:
            self.context.computer.set_variable(APPROVERS, answers.get("approvers", "").strip())
        except OSError as error:
            raise StepFailed(f"Could not save {APPROVERS}: {error}") from error
        return "Saved."


class InstalledStep:
    """The agent App installed on the repository, with every permission the harness needs."""

    id = "app-installed"
    title = "agent App installed"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Sign in with the saved key and ask GitHub."""
        repository, saved = self.context.repository, self.context.saved()
        try:
            app = self.context.apps.about(saved)
            granted = self.context.apps.installation(saved, repository)
        except (AppTokenError, KeyError) as error:
            return Found(State.OWNER, f"Could not check the agent App: {error}")
        if granted is None:
            page = f"https://github.com/apps/{app.slug}/installations/new"
            text = f"Agent App {app.slug} is not installed on {repository}. Install it at {page}."
            return Found(State.OWNER, text, page=page)
        missing = lacking(granted)
        if missing:
            account = self.context.account()
            start = account.app_page(app.slug) if account else "https://github.com/settings/apps"
            page = f"{start}/permissions"
            where = (
                account.installations_page()
                if account
                else "https://github.com/settings/installations"
            )
            text = (
                f"Agent App {app.slug} lacks: {', '.join(missing)}. Add it at {page}, accept it at "
                f"{where}, then say done."
            )
            return Found(State.OWNER, text, page=page)
        self.title = f"agent App {app.slug} installed on {repository}"
        return DONE

    def apply(self, answers: Mapping[str, str]) -> str:
        """Only the owner can install an App."""
        return ""


def app_steps(context: Context) -> list[Step]:
    """The agent App's steps in order."""
    return [AgentAppStep(context), ApproversStep(context), InstalledStep(context)]


def _are_logins(value: str) -> bool:
    """Whether a value is one or more GitHub logins."""
    return bool(re.fullmatch(r"[A-Za-z0-9-]+(\s*,\s*[A-Za-z0-9-]+)*", value.strip()))
