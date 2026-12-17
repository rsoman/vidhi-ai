"""How a command that runs a team step on GitHub starts Claude, from the workflow's environment.

Shared by `harness-pipeline run` and `harness-architecture-review start`, which read the same
settings the same way: the step's time limit, the plugin folder and where the run is.
"""

from pathlib import Path

from vidhi.config.env import environment, generic_dir
from vidhi.services.review import DEFAULT_MINUTES, TimedClaude, place_from_env
from vidhi.services.run_step import ClaudeRun


def claude_run_from_environment(root: Path) -> ClaudeRun[TimedClaude]:
    """The ClaudeRun for a step in the checkout at root.

    On the owner's own computer (not GitHub Actions) the installed plugin is used and the run is
    recorded as local.

    How: the time limit is VIDHI_STEP_TIMEOUT_MIN minutes (default DEFAULT_MINUTES); the plugin is
    loaded from VIDHI_PLUGIN_DIR when set (a runner has nothing installed); the place says the run
    is on GitHub and whether its transcript may be kept.
    """
    env = environment()
    if env.get("GITHUB_ACTIONS") != "true":
        # The owner's own computer: the installed plugin, and a record that says the run was local.
        minutes = float(env.get("VIDHI_STEP_TIMEOUT_MIN") or DEFAULT_MINUTES)
        return ClaudeRun(TimedClaude(minutes * 60), generic_dir=generic_dir(), repo=root)
    minutes = float(env.get("VIDHI_STEP_TIMEOUT_MIN") or DEFAULT_MINUTES)
    plugin = env.get("VIDHI_PLUGIN_DIR", "")
    return ClaudeRun(
        TimedClaude(minutes * 60),
        generic_dir=generic_dir(),
        repo=root,
        plugin_dir=Path(plugin) if plugin else None,
        place=place_from_env(env),
    )
