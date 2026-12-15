"""Names shared across layers: environment variable names and fixed GitHub logins.

Why here: the configuration layer reads these variables and the adapters pass them on to a team
run, so both need the same spelling, and only the bottom layer can be imported by both.
"""

# GitHub's own login for workflow jobs that post with GITHUB_TOKEN (for example walkthrough.yml).
ACTIONS_BOT = "github-actions[bot]"


# The agent App's slug, set by the workflow from create-github-app-token's app-slug output, or on
# the owner's machine. Its bot login is "<slug>[bot]"; the App's name is each project's choice.
AGENT_SLUG_VARIABLE = "VIDHI_AGENT_SLUG"


# The agent's own GitHub token: the agent App's installation token, never the owner's sign-in.
# Actions sets it from create-github-app-token; on the owner's machine harness-step mints it from
# the App key (with_agent_token, vidhi.adapters.app_token). Without either, a team run has no GitHub
# token.
AGENT_TOKEN_VARIABLE = "VIDHI_AGENT_TOKEN"  # noqa: S105 (a variable name, not a token)
