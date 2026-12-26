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
    "BASH_DEFAULT_TIMEOUT_MS",
    "BASH_MAX_TIMEOUT_MS",
    "GITHUB_REPOSITORY",
    CONFLICTS_VARIABLE,
    AGENT_SLUG_VARIABLE,
)
# Claude Code starts only with a sign-in, so it gets this; the proxy puts the real one in its place.
PLACEHOLDER = "placeholder-not-a-real-sign-in"
# The settings that send traffic through a proxy. Docker would fill them in from this machine's own,
# password and all, so the container is always given each of them.
PROXY_NAMES = tuple(
    spelled
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "FTP_PROXY", "ALL_PROXY")
    for spelled in (name, name.lower())
)


def box_env(env: Mapping[str, str], *, kind: Kind, port: int, socket: str) -> dict[str, str]:
    """What the run has inside: a few of its settings, and the way to the proxy."""
    # A project names its owners in a setting that ends in _OWNER.
    inside = {name: env[name] for name in env if name in KEPT or name.endswith("_OWNER")}
    proxy = f"http://127.0.0.1:{port}"
    sign_in = "CLAUDE_CODE_OAUTH_TOKEN" if kind == SUBSCRIPTION else "ANTHROPIC_API_KEY"
    inside |= {sign_in: PLACEHOLDER, "ANTHROPIC_BASE_URL": proxy, "VIDHI_DOOR": socket}
    inside |= dict.fromkeys(PROXY_NAMES, "")
    for name in ("HTTP_PROXY", "HTTPS_PROXY"):
        inside[name] = inside[name.lower()] = proxy
    inside["NO_PROXY"] = inside["no_proxy"] = "127.0.0.1,localhost"
    inside["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
    return inside
