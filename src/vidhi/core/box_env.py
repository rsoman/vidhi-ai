"""The settings a team run has inside its container."""

from collections.abc import Mapping

from vidhi.core.claude_sign_in import SUBSCRIPTION, Kind
from vidhi.core.constants import AGENT_SLUG_VARIABLE, CONFLICTS_VARIABLE

# The only settings of the run that go into the container. None of them holds a secret.
KEPT = (
    "HARNESS_ROLE",
    "LANG",
    "LC_ALL",
    "GIT_AUTHOR_NAME",
    "GIT_AUTHOR_EMAIL",
    "GIT_COMMITTER_NAME",
    "GIT_COMMITTER_EMAIL",
    "CLAUDE_CODE_SUBAGENT_MODEL",
    "CLAUDE_CODE_SUBAGENT_MODEL_FORCE",
    CONFLICTS_VARIABLE,
    AGENT_SLUG_VARIABLE,
)
# Claude Code starts only with a sign-in, so it gets this; the proxy puts the real one in its place.
PLACEHOLDER = "placeholder-not-a-real-sign-in"


def box_env(env: Mapping[str, str], *, kind: Kind, port: int, socket: str) -> dict[str, str]:
    """What the run has inside: a few of its settings, and the way to the proxy."""
    inside = {name: env[name] for name in KEPT if name in env}
    proxy = f"http://127.0.0.1:{port}"
    sign_in = "CLAUDE_CODE_OAUTH_TOKEN" if kind == SUBSCRIPTION else "ANTHROPIC_API_KEY"
    inside |= {sign_in: PLACEHOLDER, "ANTHROPIC_BASE_URL": proxy, "VIDHI_DOOR": socket}
    inside |= {"HTTPS_PROXY": proxy, "HTTP_PROXY": proxy, "NO_PROXY": "127.0.0.1,localhost"}
    inside["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
    return inside
