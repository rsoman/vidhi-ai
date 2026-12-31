"""The step for the secrets, which only the owner adds."""

from collections.abc import Mapping
from typing import Any, cast

from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import DONE, Found, Question, State
from vidhi.services.github_settings import SIGN_IN_SECRETS
from vidhi.services.guided_setup.context import KEY_FILE, Context

SIGN_IN_CHOICES = {"subscription": "CLAUDE_CODE_OAUTH_TOKEN", "api-key": "ANTHROPIC_API_KEY"}
KEY_SECRET = "VIDHI_AGENT_KEY"  # noqa: S105 (a name, not a key)


class SecretsStep:
    """The secrets on GitHub, checked by name."""

    id = "secrets"
    title = "secrets"

    def __init__(self, context: Context) -> None:
        """Keep what the step reads."""
        self.context = context

    def look(self, answers: Mapping[str, str]) -> Found:
        """Check by name. Values are never read, set or shown."""
        repository = self.context.repository
        result = self.context.gh.api("GET", f"repos/{repository}/actions/secrets?per_page=100")
        if not result.ok:
            return Found(State.OWNER, f"Could not read the secrets' names: {reason(result)}")
        names = _names(result.data) | self._shared()
        signed = [name for name in SIGN_IN_SECRETS if name in names]
        if len(signed) > 1:
            return Found(State.OWNER, f"Remove one of the secrets {' and '.join(signed)}.")
        key_missing = KEY_SECRET not in names
        if signed and not key_missing:
            return DONE
        kind = answers.get("sign_in", "").strip()
        if not signed and kind not in SIGN_IN_CHOICES:
            return self._ask(kind)
        return Found(State.OWNER, self._how(key_missing, "" if signed else kind))

    def apply(self, answers: Mapping[str, str]) -> str:
        """Only the owner adds a secret."""
        return ""

    def _shared(self) -> set[str]:
        """The names of the organisation's secrets this repository may use, if it has any."""
        path = f"repos/{self.context.repository}/actions/organization-secrets?per_page=100"
        result = self.context.gh.api("GET", path)
        return _names(result.data) if result.ok else set()

    def _ask(self, wrong: str) -> Found:
        """Ask which way Claude signs in on GitHub."""
        text = "How does Claude sign in on GitHub: a Claude subscription or an API key?"
        if wrong:
            text += f"\n'{wrong}' is not a choice: type subscription or api-key."
        question = Question("sign_in", "Claude on GitHub: subscription or api-key", "subscription")
        return Found(State.ASK, text, (question,))

    def _how(self, key_missing: bool, kind: str) -> str:
        """What is missing and the exact commands, for the owner's own terminal."""
        page = f"https://github.com/{self.context.repository}/settings/secrets/actions"
        missing = [KEY_SECRET] if key_missing else []
        missing += [SIGN_IN_CHOICES[kind]] if kind else []
        lines = [
            f"Not found: secret `{name}`. Add it at {page}, then say done." for name in missing
        ]
        lines.append("Or add them in your own terminal, never in a chat:")
        if key_missing:
            lines.append(f"  {self._key_command()}")
        if kind == "subscription":
            lines.append("  claude setup-token    (it prints your token; keep it to yourself)")
            lines.append(f"  gh secret set {SIGN_IN_CHOICES[kind]}    (paste the token)")
        if kind == "api-key":
            lines.append(f"  gh secret set {SIGN_IN_CHOICES[kind]}    (paste the key)")
        return "\n".join(lines)

    def _key_command(self) -> str:
        """The command that sends the key file to GitHub, as this system's terminal writes it."""
        key = self.context.saved().get(KEY_FILE, "<path of the .pem>")
        if self.context.computer.system == "Windows":
            return f'Get-Content -Raw "{key}" | gh secret set {KEY_SECRET}'
        return f'gh secret set {KEY_SECRET} < "{key}"'


def _names(data: object) -> set[str]:
    """The names in GitHub's list of secrets."""
    listed = cast(dict[str, Any], data or {})
    return {str(item["name"]) for item in listed.get("secrets", [])}
