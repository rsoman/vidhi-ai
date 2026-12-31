"""The step for the project's agent App: create one, or use one there already is."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.app_manifest import NotCreated
from vidhi.adapters.app_token import AppInfo, AppKeyRefused, AppTokenError
from vidhi.adapters.github_cli import reason
from vidhi.core.agent_app import PERMISSIONS, app_name, manifest, manual_values
from vidhi.core.guided_setup import DONE, Found, Question, State, StepFailed
from vidhi.services.github_settings import (
    APP_ID_VARIABLE,
    SLUG_VARIABLE,
    Change,
    apply,
    variable_change,
)
from vidhi.services.guided_setup.app_choice import Choice, ask, full_path, held
from vidhi.services.guided_setup.context import APP_ID, KEY_FILE, NOT_FOUND, Account, Context

_SHARED = (
    "Your other projects on this computer will use the new App. Install it on each. Projects of "
    "another account will stop working from this computer."
)


class AgentAppStep:
    """The project's agent App, its key on this computer and its two variables on GitHub."""

    id = "agent-app"
    title = "agent App key"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Done when the computer holds a working key and GitHub names the same App."""
        return self._decide(answers).found

    def apply(self, answers: Mapping[str, str]) -> str:
        """Make what was shown."""
        return self._decide(answers).make()

    def _decide(self, answers: Mapping[str, str]) -> Choice:
        """The project's App comes first, so the computer's never takes its place by accident."""
        repository = self.context.repository
        account = self.context.account()
        if account is None:
            return held(f"Could not read {repository} on GitHub.")
        app_id, slug, problem = self._named(repository)
        if problem:
            return held(f"Could not read the project's agent App, so none is created: {problem}")
        if app_id:
            return self._project_app(account, app_id, slug)
        if answers.get("key_file") or answers.get("app_id") or answers.get("agent_app") == "have":
            return self._given(account, answers)
        mine = self._computer_app()
        if answers.get("agent_app") == "create" and not mine:
            return self._new(account, replacing=False)
        if not mine:
            text = "The team works under your own GitHub App."
            if answers.get("agent_app"):
                text += "\nType create or have."
            return ask(
                text,
                Question("agent_app", "Agent App: create a new one, or use one you have "
                         "(create/have)", "create"),
            )  # fmt: skip
        return self._computers(account, mine, answers)

    def _computers(
        self, account: Account, mine: dict[str, str], answers: Mapping[str, str]
    ) -> Choice:
        """The App this computer already has: offer it, or a new one on a separate yes."""
        try:
            app = self.context.apps.about(mine)
        except AppKeyRefused:
            return self._refused(account, int(mine[APP_ID]), "")
        except AppTokenError as error:
            return held(str(error))
        if app.owner.lower() != account.login.lower():
            why = f"Your agent App {app.slug} belongs to {app.owner}, not to {account.login}."
            return self._new(account, replacing=True, why=why)
        answer = answers.get("use_app", "").strip().lower()
        if answer in ("yes", "y"):
            return self._use(account, app, mine[KEY_FILE])
        if answer in ("no", "n"):
            return self._new(account, replacing=True)
        return ask(
            f"You have the agent App {app.slug}. Use it for this project?",
            Question("use_app", f"Use the agent App {app.slug} (yes/no)", "yes"),
        )

    def _project_app(self, account: Account, app_id: int, slug: str) -> Choice:
        """The project names an App: find a key for it here, and never create another."""
        mine = self._computer_app()
        keys = [mine[KEY_FILE]] if mine.get(APP_ID) == str(app_id) else []
        if self.context.computer.key_path(app_id).is_file():
            keys.append(str(self.context.computer.key_path(app_id)))
        for key in keys:
            try:
                app = self.context.apps.about({KEY_FILE: key, APP_ID: str(app_id)})
            except AppKeyRefused:
                continue
            except AppTokenError as error:
                return held(str(error))
            return self._use(account, app, key)
        if keys:
            return self._refused(account, app_id, slug)
        page = account.app_page(slug) if slug else "https://github.com/settings/apps"
        warning = f"\n{_SHARED}" if mine else ""
        return held(
            f"This project uses the agent App {slug or app_id} and this computer has no key for "
            f"it. Make a new key at {page}, or copy the key file, and save it at "
            f"{self.context.computer.key_path(app_id)}.{warning}",
            page,
        )

    def _given(self, account: Account, answers: Mapping[str, str]) -> Choice:
        """An App the owner made by hand: ask for its key file and ID, and check them."""
        key = full_path(answers.get("key_file", ""))
        app_id = answers.get("app_id", "").strip()
        wrong: list[str] = []
        if key and not self._usable(key):
            wrong.append("Give the path of the .pem file, outside this folder, not its contents.")
        if app_id and not app_id.isdigit():
            wrong.append("The App ID is a number on the App's page.")
        if wrong or not key or not app_id:
            guide = self.context.guide("step-2-create-your-own-agent-app")
            text = f"Give your agent App's key file and ID. See {guide}"
            return ask(
                "\n".join([text, *wrong]),
                Question("key_file", "Full path of the App's key file (.pem)"),
                Question("app_id", "App ID"),
            )
        try:
            app = self.context.apps.about({KEY_FILE: key, APP_ID: app_id})
        except AppKeyRefused:
            return self._refused(account, int(app_id), "")
        except AppTokenError as error:
            return held(str(error))
        mine = self._computer_app()
        why = _SHARED if mine and mine[APP_ID] != app_id else ""
        return self._use(account, app, key, why)

    def _use(self, account: Account, app: AppInfo, key: str, why: str = "") -> Choice:
        """Set the computer's two values and the repository's two variables to this App."""
        saved = self.context.saved()
        values = {KEY_FILE: key, APP_ID: str(app.id)}
        computer = {name: value for name, value in values.items() if saved.get(name) != value}
        repository = self.context.repository
        changes = [c for c in self._variables(app.id, app.slug) if not c.done]
        if not computer and not changes:
            return Choice(DONE)
        lines: list[str] = [why] if why else []
        lines.append(f"Use the agent App {app.slug} of {account.login} for this project.")
        if computer:
            lines.append("Set for your user on this computer:")
            lines += [f"  {name} = {value}" for name, value in computer.items()]
        if changes:
            lines.append(f"Set on {repository}:")
            lines += [f"  {c.name} = {c.new}" for c in changes]

        def make() -> str:
            """Save on the computer first, so a stopped run finds the App again."""
            self._save(computer)
            self._set(changes, app.slug)
            return f"The project uses the agent App {app.slug}."

        return Choice(Found(State.CAN_DO, "\n".join(lines)), make)

    def _new(self, account: Account, *, replacing: bool, why: str = "") -> Choice:
        """Create an App on GitHub with its settings filled in."""
        login = self.context.login()
        if not account.organization and login.lower() != account.login.lower():
            return held(
                f"The repository belongs to {account.login}, so only {account.login} can create "
                f"its App: sign in to GitHub as {account.login} and run `vidhi init` again."
            )
        repository = self.context.repository
        folder = self.context.computer.key_path(0).parent
        permissions = ", ".join(f"{name}: {level}" for name, level in PERMISSIONS.items())
        lines: list[str] = [why] if why else []
        lines += [_SHARED] if replacing else []
        lines += [
            f"Open GitHub to create the agent App {app_name(account.login)} on {account.login}, "
            f"filled in, with no webhook and only for this account ({permissions}). You click "
            "Create there.",
            f"Its key is saved in {folder}, and VIDHI_AGENT_KEY_FILE and VIDHI_AGENT_APP_ID are "
            "set for your user.",
            f"Set on {repository}: variables {APP_ID_VARIABLE} and {SLUG_VARIABLE}.",
        ]
        return Choice(Found(State.CAN_DO, "\n".join(lines)), lambda: self._create(account))

    def _create(self, account: Account) -> str:
        """Run GitHub's flow, then keep the key, the values and the variables."""
        homepage = f"https://github.com/{self.context.repository}"
        # The listener puts in its own address for GitHub to come back to.
        sent = manifest(app_name(account.login), homepage, "")
        organization = account.login if account.organization else ""
        try:
            made = self.context.apps.create(sent, organization)
        except NotCreated as error:
            raise StepFailed(
                f"The agent App was not created. Nothing was saved. {error}\nTo create it by "
                f"hand, use these values, then run `vidhi init` again and answer have:\n"
                f"{manual_values()}"
            ) from None
        except KeyboardInterrupt:
            raise KeyboardInterrupt(
                "If you clicked Create, the App exists on GitHub and its key was not saved."
            ) from None
        try:
            path = self.context.computer.save_key(made.id, made.pem)
        except OSError as error:
            page = account.app_page(made.slug)
            raise StepFailed(
                f"The App {made.slug} was created, but its key could not be saved: {error}. Make "
                f"a new key at {page}."
            ) from None
        self._save({KEY_FILE: str(path), APP_ID: str(made.id)})
        self._set([c for c in self._variables(made.id, made.slug) if not c.done], made.slug)
        return f"Created the agent App {made.slug} and saved its key at {path}."

    def _refused(self, account: Account, app_id: int, slug: str) -> Choice:
        """GitHub does not take the saved key: say where to make a new one."""
        page = account.app_page(slug) if slug else "https://github.com/settings/apps"
        return held(
            f"GitHub refused the saved key of {slug or app_id}. Make a new one at {page} and save "
            f"it at {self.context.computer.key_path(app_id)}.",
            page,
        )

    def _computer_app(self) -> dict[str, str]:
        """The computer's key file and App ID, or nothing when either cannot be used."""
        saved = self.context.saved()
        key, app_id = saved.get(KEY_FILE, "").strip(), saved.get(APP_ID, "").strip()
        if app_id.isdigit() and self._usable(key):
            return {KEY_FILE: key, APP_ID: app_id}
        return {}

    def _usable(self, key: str) -> bool:
        """Whether a path is a key file outside the project."""
        if not key or "-----" in key:
            return False
        path = Path(key)
        try:
            inside = path.resolve().is_relative_to(self.context.root.resolve())
            return not inside and "PRIVATE KEY" in path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return False

    def _named(self, repository: str) -> tuple[int, str, str]:
        """The App ID and name in the repository's variables, or why they cannot be read."""
        found: list[str] = []
        for name in (APP_ID_VARIABLE, SLUG_VARIABLE):
            result = self.context.gh.api("GET", f"repos/{repository}/actions/variables/{name}")
            if not result.ok and result.status != NOT_FOUND:
                return 0, "", reason(result)
            data = cast(dict[str, Any], result.data) if result.ok else {}
            found.append(str(data.get("value", "")).strip())
        return (int(found[0]) if found[0].isdigit() else 0), found[1], ""

    def _variables(self, app_id: int, slug: str) -> list[Change]:
        """The changes for the two variables."""
        repository = self.context.repository
        return [
            variable_change(self.context.gh, repository, APP_ID_VARIABLE, str(app_id)),
            variable_change(self.context.gh, repository, SLUG_VARIABLE, slug),
        ]

    def _save(self, values: Mapping[str, str]) -> None:
        """Keep values for the user on this computer."""
        for name, value in values.items():
            try:
                self.context.computer.set_variable(name, value)
            except OSError as error:
                raise StepFailed(f"Could not save {name}: {error}") from error

    def _set(self, changes: list[Change], slug: str) -> None:
        """Set the repository's variables; a refusal says the App is kept."""
        for change in changes:
            refused = apply(self.context.gh, change)
            if refused:
                raise StepFailed(
                    f"The agent App {slug} and its key are saved, but GitHub refused "
                    f"{change.name}: {refused}"
                )
