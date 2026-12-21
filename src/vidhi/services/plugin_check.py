"""Check that a team run would load the vidhi plugin, before the team does any work.

The plugin holds the team's rules and the guard that checks every action. Without it, Claude Code
still runs, but with no rules and no guard. So we start Claude Code once with `/usage`, a built-in
command that costs nothing and does no work, and read which plugins it loaded.
"""

from pathlib import Path

from vidhi.adapters.claude_cli import claude_command, run_claude
from vidhi.core.run_output import loaded_plugins, session_started

PLUGIN = "vidhi"
NO_WORK_PROMPT = "/usage"
# Starts Claude Code. Tests replace it, so they never start the real program.
PREFLIGHT = run_claude


def plugin_problem(
    step: str, *, model: str, plugin_dir: Path | None, env: dict[str, str]
) -> str | None:
    """None when the plugin loads. Otherwise, a message saying what is wrong and what to do."""
    command = claude_command(NO_WORK_PROMPT, model=model, plugin_dir=plugin_dir)
    output = PREFLIGHT(command, env)
    if PLUGIN in loaded_plugins(output):
        return None
    if not session_started(output):
        return (
            f"Step '{step}' did not start: Claude Code did not start, so the harness could not "
            "check that its plugin loads. Check that `claude` is installed and signed in."
        )
    where = f"from the folder {plugin_dir}" if plugin_dir else "from the installed plugins"
    return (
        f"Step '{step}' did not start: the harness's plugin did not load ({where}), so the team "
        "would run without its rules and its guard. On your computer, install the plugin as the "
        "setup guide says (in a vidhi-ai checkout, set VIDHI_PLUGIN_DIR to the checkout folder). "
        "On GitHub, report it: the workflow passes the plugin folder itself."
    )
