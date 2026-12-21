"""`harness-hook`: the plugin's hook command for every event it handles.

- PreToolUse: reads the tool call, asks guard.decide, and exits 0 (allow) or 2 (block, with the
  reason on stderr). In a team run an allowed call is also approved, as nobody is there to approve.
- UserPromptExpansion: a vidhi: team step typed without a role is refused.
- SessionStart: an agent run gets the always-on rules as context.

Claude Code treats exit code 1 as non-blocking, so every error path in a team run exits 2: when in
doubt, block. The plugin's hooks.json also sets onFailure "block" on the guard, so a hook that
cannot start blocks the call too.
"""

import io
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, TextIO, cast

from vidhi.adapters import launcher
from vidhi.config.env import generic_dir
from vidhi.core.guard import decide
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.rules import RulesError, resolve_rule
from vidhi.core.run_record import vidhi_version

# Claude Code hook exit codes: 0 lets the call through, 2 blocks it (1 would not block).
ALLOW = 0
BLOCK = 2
# Tells Claude Code to let the call go ahead without asking. Its own deny rules still apply.
APPROVE = json.dumps(
    {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow"}}
)


def run_hook(stdin: TextIO, stderr: TextIO, *, role: str | None, project_dir: Path) -> int:
    """Run the guard for one tool call and return the process exit code.

    Why it takes stdin, stderr, role and folder as parameters instead of reading them itself: tests
    can pass in-memory streams and a temp folder, with no environment variables to set or restore.

    How: no role means a person's own session, so allow at once. Then read the JSON Claude Code
    sends ({"tool_name": ..., "tool_input": {...}}), load the project's settings, and ask
    guard.decide. Every failure on the way (bad JSON, missing settings) blocks with a reason, never
    allows.
    """
    if role is None:
        return ALLOW
    try:
        payload: Any = json.load(stdin)
        tool_name = payload["tool_name"]
        tool_input = payload.get("tool_input", {})
        if not isinstance(tool_name, str) or not isinstance(tool_input, dict):
            raise TypeError("tool_name or tool_input has the wrong type")
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        stderr.write(f"Harness guard could not read the tool call ({error}); blocked.\n")
        return BLOCK
    try:
        project = load_project(project_dir)
    except ProjectConfigError as error:
        stderr.write(f"Harness guard blocked the call: {error}\n")
        return BLOCK
    decision = decide(role, tool_name, tool_input, project)  # pyright: ignore[reportUnknownArgumentType]
    if decision.allowed:
        return ALLOW
    stderr.write(f"Harness guard ({role}): {decision.reason}\n")
    return BLOCK


# The plugin's commands are namespaced "vidhi:<step>".
COMMAND_PREFIX = "vidhi:"
# The one command that belongs to a person's own session: it starts harness-step runs itself.
OWNER_COMMANDS = {"vidhi:run"}
# The rule file a SessionStart hook prints into every agent run.
ALWAYS_ON = "always-on.md"


# Exempt from the argument limit: the three streams and the run's settings are passed in so
# tests can drive one hook event without a real process; the settings are named at every call.
def run_event(  # noqa: PLR0913
    stdin: TextIO,
    stdout: TextIO,
    stderr: TextIO,
    *,
    role: str | None,
    project_dir: Path,
    rules_dir: Path | None,
    ensure_launcher: Callable[[], str | None] = lambda: None,
) -> int:
    """Handle one plugin hook event and return the process exit code.

    Why one entry point for three events: the plugin's hooks.json calls the same command for
    PreToolUse, UserPromptExpansion and SessionStart, and Claude Code names the event in the JSON
    it sends (hook_event_name), so one small dispatcher is simpler than three commands to install.

    How:
    1. read the event JSON. If it cannot be read: with no role (a person's own session, which is
       never limited) allow; with a role, block, as the guard always has;
    2. UserPromptExpansion goes to _expansion. SessionStart first makes sure the hook launcher is
       installed (ensure_launcher returns a problem or None; a problem is reported with exit 2,
       because without the launcher every later hook fails and blocks), then _session_start;
    3. anything else, including an event with no name, is a tool call for the guard (run_hook's
       rules), so the hook keeps working however Claude Code labels PreToolUse.
    """
    raw = stdin.read()
    try:
        payload: Any = json.loads(raw)
        if not isinstance(payload, dict):
            raise TypeError("the event is not a JSON object")
    except (ValueError, TypeError) as error:
        if role is None:
            return ALLOW
        stderr.write(f"Harness guard could not read the tool call ({error}); blocked.\n")
        return BLOCK
    event = cast(dict[str, Any], payload)
    name = event.get("hook_event_name")
    if name == "UserPromptExpansion":
        return _expansion(event, stderr, role=role)
    if name == "SessionStart":
        # Every session, the owner's included: the guard runs through the launcher
        # (vidhi.adapters.launcher).
        problem = ensure_launcher()
        if problem:
            stderr.write(f"The vidhi hook launcher is not installed: {problem}\n")
            return BLOCK
        return _session_start(
            stdout, stderr, role=role, project_dir=project_dir, rules_dir=rules_dir
        )
    code = run_hook(io.StringIO(raw), stderr, role=role, project_dir=project_dir)
    if code == ALLOW and role is not None:
        # A team run has nobody to approve calls, so the guard approves what it allows.
        stdout.write(APPROVE + "\n")
    return code


def _expansion(event: dict[str, Any], stderr: TextIO, *, role: str | None) -> int:
    """Allow or block one slash command before it expands.

    Why: an unset role means a person's own session, where the guard lets everything through. A
    team step started there would run unguarded, so it is refused, with the harness-step command
    that runs it properly. The reverse also holds: vidhi:run starts harness-step runs itself, so a
    team member (role set) may not start it.

    How: commands from other plugins or the person's own are not the harness's business. For a
    vidhi: command, block (exit 2, reason on stderr, which Claude Code shows) when a step has no
    role or when vidhi:run has one; otherwise allow. The skill's own first line checks the role
    again, in case this hook does not fire.
    """
    command = str(event.get("command_name") or "")
    if not command.startswith(COMMAND_PREFIX):
        return ALLOW
    if command in OWNER_COMMANDS:
        if role is None:
            return ALLOW
        stderr.write(f"/{command} is for the owner's own session; a team member cannot start it.\n")
        return BLOCK
    if role is not None:
        return ALLOW
    step = command.removeprefix(COMMAND_PREFIX)
    target = str(event.get("command_args") or "<pr or issue>").strip()
    stderr.write(
        f"/{command} is a team step and needs a team role. Start it with "
        f"`harness-step {step} {target}`, which sets the role and the guard.\n"
    )
    return BLOCK


def _session_start(
    stdout: TextIO, stderr: TextIO, *, role: str | None, project_dir: Path, rules_dir: Path | None
) -> int:
    """Print the always-on rules into an agent run's context.

    Why only with a role: the rules are for the team, never for the owner's own sessions. Why the
    same layering as every rule: a project can replace always-on.md or add an always-on.extra.md.
    How: resolve the rule; print it (Claude Code adds a SessionStart hook's output to the context).
    If it cannot be resolved, say so on stderr and exit 2: a SessionStart hook cannot stop the
    session, but the error is shown instead of the run starting quietly without its rules.
    """
    if role is None:
        return ALLOW
    if rules_dir is None:
        stderr.write(
            "Cannot find the always-on rules: set CLAUDE_PLUGIN_ROOT or VIDHI_RULES_DIR.\n"
        )
        return BLOCK
    try:
        rule = resolve_rule(ALWAYS_ON, rules_dir, project_dir)
    except RulesError as error:
        stderr.write(f"Cannot load the always-on rules: {error}\n")
        return BLOCK
    stdout.write(rule.text.rstrip() + "\n")
    return ALLOW


def _installed_launcher() -> str | None:
    """Install this version's launcher if needed (vidhi.adapters.launcher).

    Returns None when it is ready, else why not.

    Outside a plugin (CLAUDE_PLUGIN_ROOT or CLAUDE_PLUGIN_DATA unset, as when a developer runs
    the hook by hand) there is nothing to install, so it is ready.
    """
    root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if not root or not data:
        return None
    try:
        launcher.ensure_launcher(
            Path(root),
            Path(data),
            vidhi_version(),
            run=launcher.run_command,
            windows=os.name == "nt",
        )
    except launcher.LauncherError as error:
        return str(error)
    return None


def main() -> None:
    """Console entry point `harness-hook`, called by Claude Code before every tool call.

    Reads HARNESS_ROLE (an empty value counts as none) and CLAUDE_PROJECT_DIR, which Claude Code
    sets for hooks. The broad except is deliberate: even a bug in the guard must block, not let the
    call through, because an exception would otherwise exit with code 1, which Claude Code does not
    treat as a block.
    """
    role = os.environ.get("HARNESS_ROLE") or None
    project_dir = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())
    try:
        code = run_event(
            sys.stdin,
            sys.stdout,
            sys.stderr,
            role=role,
            project_dir=project_dir,
            rules_dir=generic_dir(),
            ensure_launcher=_installed_launcher,
        )
    except Exception as error:  # fail closed on anything unexpected
        sys.stderr.write(f"Harness guard failed ({error}); blocked.\n")
        code = BLOCK
    sys.exit(code)
