"""How a command that runs a team step starts Claude."""

import shutil
from pathlib import Path

from vidhi.config.env import environment, generic_dir, plugin_folder
from vidhi.services.box_step import BoxedStep
from vidhi.services.review import DEFAULT_MINUTES, TimedClaude, place_from_env
from vidhi.services.run_step import ClaudeRun


def claude_run_from_environment(root: Path) -> ClaudeRun[TimedClaude]:
    """Claude's settings for a step: in the container on GitHub, plainly on the owner's
    computer, where the record says the run was local."""
    if environment().get("GITHUB_ACTIONS") == "true":
        return boxed_claude_run(root)
    return ClaudeRun(
        TimedClaude(_seconds()),
        generic_dir=generic_dir(),
        repo=root,
        plugin_dir=plugin_folder(),
    )


def boxed_claude_run(root: Path) -> ClaudeRun[TimedClaude]:
    """Claude's settings for a step on GitHub: all of it runs in the container."""
    env = environment()
    program = shutil.which("claude")
    plugin = plugin_folder()
    box = BoxedStep(
        root,
        plugin=plugin,
        claude=Path(program) if program else None,
        default=env.get("VIDHI_DEFAULT_BRANCH", ""),
    )
    return ClaudeRun(
        TimedClaude(_seconds(), runner=box),
        generic_dir=generic_dir(),
        repo=root,
        plugin_dir=plugin,
        place=place_from_env(env),
        box=box,
    )


def _seconds() -> float:
    """The time limit of one step."""
    return float(environment().get("VIDHI_STEP_TIMEOUT_MIN") or DEFAULT_MINUTES) * 60
