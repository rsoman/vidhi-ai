"""Which Claude sign-in a run uses: a subscription or an API key, never both."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

SUBSCRIPTION_VARIABLE = "CLAUDE_CODE_OAUTH_TOKEN"
KEY_VARIABLE = "ANTHROPIC_API_KEY"
# Everything that can sign Claude in, to be kept out of test runs and hidden in output.
SIGN_IN_VARIABLES = (SUBSCRIPTION_VARIABLE, KEY_VARIABLE)
# What `claude auth status` calls no sign-in, and a saved subscription. The names for a saved
# subscription are not seen on a real one yet; any other name stops a run that has a key.
NO_SIGN_IN = "none"
SAVED_SUBSCRIPTION = frozenset({"claude.ai", "oauth_token"})
# A key that Claude Code's own settings point to.
SAVED_KEY = {"api_key", "api_key_helper"}

BOTH = "Found both a subscription and an API key. Remove one, then run again."
CANNOT_TELL = "Cannot tell whether a subscription is signed in, so the API key is not used."
MISSING = (
    f"No Claude sign-in. Set {SUBSCRIPTION_VARIABLE} (a subscription) or "
    f"{KEY_VARIABLE} (an API key): as a repository secret on GitHub, which the project's "
    "workflow files must pass on, or on your computer, where signing in to Claude Code also works."
)


def secret_problem(environ: Mapping[str, str]) -> str:
    """What is wrong with the sign-in secrets a workflow handed over, or "" when one is set."""
    given = [f"secret {name}" for name in SIGN_IN_VARIABLES if _has(environ, name)]
    if len(given) == 1:
        return ""
    if given:
        return f"{' and '.join(given)} (keep only one)"
    return " or ".join(f"secret {name}" for name in SIGN_IN_VARIABLES)


@dataclass(frozen=True)
class Kind:
    """One way of signing in, with everything that differs between the ways."""

    name: str
    variable: str
    record_words: str
    refused: str
    next_step: str
    billed: str = ""


SUBSCRIPTION = Kind(
    name="subscription",
    variable=SUBSCRIPTION_VARIABLE,
    record_words="Used a subscription.",
    refused=(
        f"Claude refused the subscription token: renew {SUBSCRIPTION_VARIABLE} "
        "(`claude setup-token`) and update the repository secret."
    ),
    next_step=(
        "Wait until your Claude limit is back, or put a new token in the secret "
        f"`{SUBSCRIPTION_VARIABLE}` in the repository's settings."
    ),
)
_KEY_REFUSED = "Claude refused the API key: check the key, its credit and its limits."
API_KEY = Kind(
    name="api-key",
    variable=KEY_VARIABLE,
    record_words="Used an API key.",
    refused=_KEY_REFUSED,
    next_step=_KEY_REFUSED,
    billed="This run uses your API key and is billed to it.",
)


@dataclass(frozen=True)
class SignIn:
    """The sign-in a run uses, or why it may not start. No kind means it is not known."""

    kind: Kind | None = None
    problem: str = ""

    def env_from(self, source: Mapping[str, str]) -> dict[str, str]:
        """The one sign-in setting Claude may get from source, if there is one."""
        if self.kind is None or not source.get(self.kind.variable):
            return {}
        return {self.kind.variable: source[self.kind.variable]}


# A run on a subscription, the usual case.
ON_SUBSCRIPTION = SignIn(SUBSCRIPTION)
# For a child process that must not sign Claude in.
NOTHING_GIVEN = SignIn()


def without_sign_in(source: Mapping[str, str]) -> dict[str, str]:
    """A copy of the settings that cannot sign Claude in."""
    return {name: value for name, value in source.items() if name not in SIGN_IN_VARIABLES}


def kind_given(environ: Mapping[str, str]) -> Kind:
    """Which way of signing in the settings point to, to say what to fix when Claude refuses."""
    return API_KEY if _has(environ, KEY_VARIABLE) else SUBSCRIPTION


def _has(environ: Mapping[str, str], name: str) -> bool:
    """Whether a setting holds something."""
    return bool(environ.get(name, "").strip())


def choose(environ: Mapping[str, str], *, saved: Callable[[], str]) -> SignIn:
    """Pick the sign-in from what is there. saved says how Claude Code is signed in on this
    computer, or "" when it cannot be read; it is asked only when needed.
    """
    key, token = _has(environ, KEY_VARIABLE), _has(environ, SUBSCRIPTION_VARIABLE)
    if key and token:
        return SignIn(problem=BOTH)
    if token:
        return SignIn(SUBSCRIPTION)
    if environ.get("GITHUB_ACTIONS") == "true":
        return SignIn(API_KEY) if key else SignIn(problem=MISSING)
    method = saved()
    if not key:
        return _saved_only(method)
    if method == NO_SIGN_IN:
        return SignIn(API_KEY)
    return SignIn(problem=BOTH if method in SAVED_SUBSCRIPTION else CANNOT_TELL)


def _saved_only(method: str) -> SignIn:
    """The sign-in when neither variable is set, going by what Claude Code has saved."""
    if method in ("", NO_SIGN_IN):
        return SignIn(problem=MISSING)
    if method in SAVED_SUBSCRIPTION:
        return SignIn(SUBSCRIPTION)
    if method in SAVED_KEY:
        return SignIn(API_KEY)
    # Some other way of signing in: run as before, without saying who pays.
    return SignIn()
