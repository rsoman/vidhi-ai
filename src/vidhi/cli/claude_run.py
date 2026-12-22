"""How a command that runs a team step on GitHub starts Claude."""

from pathlib import Path

from vidhi.config.env import environment, generic_dir
from vidhi.services.review import DEFAULT_MINUTES, TimedClaude, place_from_env
from vidhi.services.run_step import ClaudeRun


def claude_run_from_environment(root: Path) -> ClaudeRun[TimedClaude]:
    """Claude's settings for a step: time limit, plugin folder and where it runs."""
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
