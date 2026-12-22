"""Checks the settings the architecture review's workflow needs, so a missing one gets a clear
message.
"""

from collections.abc import Mapping

# (kind, name) of what every job needs: the approvers, and the agent App's ID and key.
BASE = (
    ("variable", "HARNESS_OWNER"),
    ("variable", "VIDHI_AGENT_APP_ID"),
    ("secret", "VIDHI_AGENT_KEY"),
)
CLAUDE = (("secret", "CLAUDE_CODE_OAUTH_TOKEN"),)


def missing_settings(environ: Mapping[str, str], *, claude: bool) -> list[str]:
    """Each missing or unusable setting, by name and never by value."""
    needed = BASE + (CLAUDE if claude else ())
    missing: list[str] = []
    for kind, name in needed:
        value = environ.get(name, "").strip()
        if not value:
            missing.append(f"{kind} {name}")
        elif name == "VIDHI_AGENT_APP_ID" and not value.isdigit():
            missing.append(f"{kind} {name} (must be the App's numeric ID)")
    return missing
