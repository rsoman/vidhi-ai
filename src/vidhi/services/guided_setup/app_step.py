"""The step for the project's agent App: create one, or use one there already is."""

from collections.abc import Mapping

from vidhi.adapters.app_manifest import NotCreated
from vidhi.adapters.app_token import AppInfo, AppKeyRefused, AppTokenError
from vidhi.core.agent_app import PERMISSIONS, app_name, manifest, manual_values
from vidhi.core.guided_setup import DONE, Found, Question, State, StepFailed
from vidhi.services.github_settings import APP_ID_VARIABLE, SLUG_VARIABLE
from vidhi.services.guided_setup.app_choice import Choice, ask, full_path, held
from vidhi.services.guided_setup.app_record import (
    computer_app,
    named_app,
    record_app,
    replaces_app,
    usable_key,
    variable_changes,
)
from vidhi.services.guided_setup.context import APP_ID, KEY_FILE, Account, Context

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
        app_id, slug, problem = named_app(self.context)
        if problem:
            return held(f"Could not read the project's agent App, so none is created: {problem}")
        if app_id:
            return self._project_app(account, app_id, slug)
        if answers.get("key_file") or answers.get("app_id") or answers.get("agent_app") == "have":
            return self._given(account, answers)
        mine = computer_app(self.context)
        if answers.get("agent_app") == "create" and not mine:
            return self._new(account)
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
        app_id = int(mine[APP_ID])
        try:
            found = self._working_key(app_id, [mine[KEY_FILE]])
        except AppTokenError as error:
            return held(str(error))
        if found is None:
            return self._refused(account, app_id, "")
        app, key = found
        if app.owner.lower() != account.login.lower():
            why = f"Your agent App {app.slug} belongs to {app.owner}, not to {account.login}."
            return self._new(account, why=why)
        answer = answers.get("use_app", "").strip().lower()
        if answer in ("yes", "y"):
            return self._use(account, app, key)
        if answer in ("no", "n"):
            return self._new(account)
        return ask(
            f"You have the agent App {app.slug}. Use it for this project?",
            Question("use_app", f"Use the agent App {app.slug} (yes/no)", "yes"),
        )

    def _working_key(self, app_id: int, keys: list[str]) -> tuple[AppInfo, str] | None:
        """The first key GitHub takes for the App, also looking where a new one is to be saved.
        None when GitHub refuses them all."""
        expected = self.context.computer.key_path(app_id)
        if expected.is_file() and str(expected) not in keys:
            keys = [*keys, str(expected)]
        for key in keys:
            try:
                return self.context.apps.about({KEY_FILE: key, APP_ID: str(app_id)}), key
            except AppKeyRefused:
                continue
        return None

    def _project_app(self, account: Account, app_id: int, slug: str) -> Choice:
        """The project names an App: find a key for it here, and never create another."""
        mine = computer_app(self.context)
        keys = [mine[KEY_FILE]] if mine.get(APP_ID) == str(app_id) else []
        try:
            found = self._working_key(app_id, keys)
        except AppTokenError as error:
            return held(str(error))
        if found:
            return self._use(account, *found)
        if keys or self.context.computer.key_path(app_id).is_file():
            return self._refused(account, app_id, slug, named=True)
        page = account.app_page(slug) if slug else "https://github.com/settings/apps"
        warning = f"\n{_SHARED}" if replaces_app(self.context, app_id) else ""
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
        if key and not usable_key(self.context, key):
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
        return self._use(account, app, key)

    def _use(self, account: Account, app: AppInfo, key: str) -> Choice:
        """Set the computer's two values and the repository's two variables to this App."""
        repository = self.context.repository
        if app.owner.lower() != account.login.lower():
            return held(
                f"The agent App {app.slug} belongs to {app.owner}, not to {account.login}, so it "
                f"cannot be installed on {repository}. {self._forget()}"
            )
        saved = self.context.saved()
        values = {KEY_FILE: key, APP_ID: str(app.id)}
        computer = {name: value for name, value in values.items() if saved.get(name) != value}
        changes = variable_changes(self.context, app.id, app.slug)
        if not computer and not changes:
            return Choice(DONE)
        lines = [_SHARED] if replaces_app(self.context, app.id) else []
        lines.append(f"Use the agent App {app.slug} of {account.login} for this project.")
        if computer:
            lines.append("Set for your user on this computer:")
            lines += [f"  {name} = {value}" for name, value in computer.items()]
        if changes:
            lines.append(f"Set on {repository}:")
            lines += [f"  {c.name} = {c.new}" for c in changes]

        def make() -> str:
            """Record the App."""
            record_app(self.context, computer, changes, app.slug)
            return f"The project uses the agent App {app.slug}."

        return Choice(Found(State.CAN_DO, "\n".join(lines)), make)

    def _new(self, account: Account, why: str = "") -> Choice:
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
        if replaces_app(self.context):
            if not computer_app(self.context):
                lines.append("The agent App saved on this computer cannot be used.")
            lines.append(_SHARED)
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
            raise StepFailed(self._by_hand(account, str(error))) from None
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
        self._check_owner(account, made.id, made.slug, str(path))
        values = {KEY_FILE: str(path), APP_ID: str(made.id)}
        changes = variable_changes(self.context, made.id, made.slug)
        record_app(self.context, values, changes, made.slug)
        return f"Created the agent App {made.slug} and saved its key at {path}."

    def _by_hand(self, account: Account, why: str) -> str:
        """What to say when no App was created, with the values to create it oneself."""
        homepage = f"https://github.com/{self.context.repository}"
        step = self.context.guide("step-3-keep-the-private-key-on-your-computer")
        return (
            f"The agent App was not created. Nothing was saved. {why}\nTo create it by hand, "
            f"use these values:\n{manual_values(app_name(account.login), homepage)}\nThen set "
            f"VIDHI_AGENT_KEY_FILE and VIDHI_AGENT_APP_ID as {step} says and run `vidhi init` "
            "again: it offers that App."
        )

    def _check_owner(self, account: Account, app_id: int, slug: str, key: str) -> None:
        """Stop before anything is set when the browser made the App on another account."""
        try:
            app = self.context.apps.about({KEY_FILE: key, APP_ID: str(app_id)})
        except AppTokenError:
            # The App is new and its key just arrived; the check of the installation follows.
            return
        if app.owner.lower() != account.login.lower():
            raise StepFailed(
                f"GitHub created the App {slug} on {app.owner}, not on {account.login}: your "
                f"browser is signed in as {app.owner}. Nothing was set. Delete the App there, "
                f"sign in to GitHub in the browser as {account.login} and try again."
            )

    def _refused(self, account: Account, app_id: int, slug: str, named: bool = False) -> Choice:
        """GitHub does not take the saved key: say where to make a new one."""
        page = account.app_page(slug) if slug else "https://github.com/settings/apps"
        text = (
            f"GitHub refused the saved key of {slug or app_id}. Make a new one at {page} and save "
            f"it at {self.context.computer.key_path(app_id)}."
        )
        if named:
            text += f" If the App no longer exists: {self._forget()}"
        return held(text, page)

    def _forget(self) -> str:
        """How to make the project stop naming its App."""
        return (
            f"Delete the variables {APP_ID_VARIABLE} and {SLUG_VARIABLE} at https://github.com/"
            f"{self.context.repository}/settings/variables/actions if they name it, then run "
            "`vidhi init` again."
        )
