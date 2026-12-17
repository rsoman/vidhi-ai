"""The settings the architecture review's workflow needs, checked before anything uses them.

Why: a reusable workflow cannot name a missing variable or secret itself, so without this check a
missing App key would surface as the App-token action's own error, on every merged PR for the
reminder job.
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
    """Each variable or secret that is missing or unusable, named by kind and name, never by value.

    How: every name must be set to something other than spaces; the App ID must also be digits,
    because the App-token action would otherwise fail later with a less clear message. The Claude
    token is asked for only by the job that runs Claude (claude=True).
    """
    needed = BASE + (CLAUDE if claude else ())
    missing: list[str] = []
    for kind, name in needed:
        value = environ.get(name, "").strip()
        if not value:
            missing.append(f"{kind} {name}")
        elif name == "VIDHI_AGENT_APP_ID" and not value.isdigit():
            missing.append(f"{kind} {name} (must be the App's numeric ID)")
    return missing
