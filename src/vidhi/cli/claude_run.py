"""How a command that runs a team step on GitHub starts Claude."""

from pathlib import Path

from vidhi.config.env import environment, generic_dir, plugin_folder
from vidhi.services.review import DEFAULT_MINUTES, TimedClaude, place_from_env
from vidhi.services.run_step import ClaudeRun


def claude_run_from_environment(root: Path) -> ClaudeRun[TimedClaude]:
    """Claude's settings for a step: time limit, plugin folder and where it runs."""
    env = environment()
    if env.get("GITHUB_ACTIONS") != "true":
        # The owner's own computer: the record says the run was local.
        minutes = float(env.get("VIDHI_STEP_TIMEOUT_MIN") or DEFAULT_MINUTES)
        return ClaudeRun(
            TimedClaude(minutes * 60),
            generic_dir=generic_dir(),
            repo=root,
            plugin_dir=plugin_folder(),
        )
    minutes = float(env.get("VIDHI_STEP_TIMEOUT_MIN") or DEFAULT_MINUTES)
    return ClaudeRun(
        TimedClaude(minutes * 60),
        generic_dir=generic_dir(),
        repo=root,
        plugin_dir=plugin_folder(),
        place=place_from_env(env),
    )
