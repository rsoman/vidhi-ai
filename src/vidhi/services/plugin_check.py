"""Whether a team run would load the harness's plugin, checked before the team does any work.

Why: the plugin carries the team's rules and the tool guard that runs before every tool call. A
run without it works unguarded, and Claude Code does not stop it: a missing plugin only means its
skills and hooks are not there. So every team step asks Claude Code first, with the run's own
command line, environment and plugin folder, which plugins it loads.

How the asking costs nothing: the question is `/usage`, a built-in command that Claude Code
answers itself, with no model turn and no tool. Its first output line, the session's init, lists
the loaded plugins exactly as the real run would load them.
"""

from pathlib import Path

from vidhi.adapters.claude_cli import claude_command, run_claude
from vidhi.core.run_output import loaded_plugins, session_started

# The plugin's name in Claude Code: skills are /vidhi:<step> because of it.
PLUGIN = "vidhi"
# The built-in command used to start a session that does no work.
NO_WORK_PROMPT = "/usage"
# Runs the check's command and returns its output. The real Claude Code runner; tests replace it.
PREFLIGHT = run_claude


def plugin_problem(
    step: str, *, model: str, plugin_dir: Path | None, env: dict[str, str]
) -> str | None:
    """None when a run of step would load the plugin, else the message that says what is wrong.

    How:
    1. build the step's own command line with the no-work prompt and the same model and plugin
       folder (no turn cap: the prompt takes no turn);
    2. run it with the run's environment (the same home, role and tokens as the real run), through
       PREFLIGHT, the module's runner, looked up at call time so tests can replace it;
    3. read the plugins from the init line; vidhi among them means the run is guarded. Output
       with no init line at all means Claude Code itself did not start, which is said instead.
    """
    command = claude_command(NO_WORK_PROMPT, model=model, plugin_dir=plugin_dir)
    output = PREFLIGHT(command, env)
    if PLUGIN in loaded_plugins(output):
        return None
    if not session_started(output):
        return (
            f"Step '{step}' did not start: Claude Code did not start a session, so the harness "
            "could not check that its plugin loads. Check that `claude` is installed and signed in."
        )
    where = (
        f"from the folder {plugin_dir}" if plugin_dir is not None else "from the installed plugins"
    )
    return (
        f"Step '{step}' did not start: the harness's plugin did not load ({where}), so the team "
        "would run without its rules and its guard. On your computer, install the plugin as the "
        "setup guide says (in a vidhi-ai checkout, set VIDHI_PLUGIN_DIR to the checkout folder). "
        "On GitHub, report it: the workflow passes the plugin folder itself."
    )
