"""The settings a team run has inside its container."""

from collections.abc import Mapping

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
    "GITHUB_REPOSITORY",
    CONFLICTS_VARIABLE,
    AGENT_SLUG_VARIABLE,
)
# The settings that send traffic through a proxy. Docker would fill them in from this machine's own,
# password and all, so the container is always given each of them.
PROXY_NAMES = tuple(
    spelled
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "FTP_PROXY", "ALL_PROXY")
    for spelled in (name, name.lower())
)


def box_env(env: Mapping[str, str], *, port: int, socket: str) -> dict[str, str]:
    """What the team's commands have inside: a few of the run's settings, and the way out."""
    # A project names its owners in a setting that ends in _OWNER.
    inside = {name: env[name] for name in env if name in KEPT or name.endswith("_OWNER")}
    proxy = f"http://127.0.0.1:{port}"
    inside["VIDHI_DOOR"] = socket
    inside |= dict.fromkeys(PROXY_NAMES, "")
    for name in ("HTTP_PROXY", "HTTPS_PROXY"):
        inside[name] = inside[name.lower()] = proxy
    inside["NO_PROXY"] = inside["no_proxy"] = "127.0.0.1,localhost"
    return inside
