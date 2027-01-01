"""harness-hook: the plugin's hook command.

It checks each tool call of a team run, refuses a team step typed without a role, and gives a
team run its rules. When in doubt it blocks, with exit code 2, because Claude Code lets a call
through on exit code 1.
"""

import io
import json
import os
import re
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, TextIO, cast

from vidhi.adapters import launcher
from vidhi.config.env import (
    environment,
    generic_dir,
    issues_by_command_only,
    settings_folder,
)
from vidhi.core.constants import CONFLICTS_VARIABLE, GUARD_SIGN_VARIABLE
from vidhi.core.guard import also_outside, also_writes, decide
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.rules import RulesError, resolve_rule
from vidhi.core.run_record import vidhi_version
from vidhi.services import plan_lock
from vidhi.services.box_guard import (
    BOX_VARIABLE,
    call_ended,
    check_call,
    guard_failed,
    writable_places,
)

# Claude Code hook exit codes: 0 lets the call through, 2 blocks it (1 would not block).
ALLOW = 0
# A push typed to git itself, which the harness's own push command does not check.
GIT_PUSH = re.compile(r"\bgit\b[^;&|\n]*\bpush\b")
BLOCK = 2
# Tells Claude Code to let the call go ahead without asking. Its own deny rules still apply.
APPROVE = json.dumps(
    {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow"}}
)


# The events after a tool call, which let the team's container run on.
AFTER_EVENTS = ("PostToolUse", "PostToolUseFailure", "PostToolBatch")


def run_hook(
    stdin: TextIO, stderr: TextIO, *, role: str | None, project_dir: Path, interview: bool = False
) -> int:
    """Check one tool call and return the exit code. Anything that goes wrong blocks. The streams
    are passed in for tests.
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
        project = load_project(project_dir, settings=settings_folder(project_dir))
    except ProjectConfigError as error:
        stderr.write(f"Harness guard blocked the call: {error}\n")
        return BLOCK
    project = also_writes(
        project, role, frozenset(environment().get(CONFLICTS_VARIABLE, "").splitlines())
    )

    box = environment().get(BOX_VARIABLE)
    if box:
        project = also_outside(project, writable_places(Path(box)))

    def rules(given: dict[str, Any]) -> str | None:
        """Why the role's rules refuse the call with these inputs, or None."""
        decision = decide(role, tool_name, given, project, interview=interview)
        if not decision.allowed:
            return decision.reason
        # With a container, the push happens outside, where the plan is checked. Git is not run
        # here, because the team writes the clone's Git settings.
        if box:
            return None
        return _plan_push_refusal(tool_name, given, project_dir) or None

    # The inputs were checked to be a dictionary above.
    given = cast(dict[str, Any], tool_input)
    refusal = check_call(Path(box), payload, rules) if box else rules(given)
    if refusal is None:
        return ALLOW
    stderr.write(f"Harness guard ({role}): {refusal}\n")
    return BLOCK


def _plan_push_refusal(tool_name: str, tool_input: dict[str, Any], project_dir: Path) -> str:
    """Why a plain git push may not run in a tests step, or ""."""
    command = tool_input.get("command")
    if tool_name != "Bash" or not isinstance(command, str) or not GIT_PUSH.search(command):
        return ""
    return plan_lock.refusal(project_dir, environment())


# The plugin's commands are namespaced "vidhi:<step>".
COMMAND_PREFIX = "vidhi:"
# The commands that belong to a person's own session: running a ticket and setting a project up.
OWNER_COMMANDS = {"vidhi:run", "vidhi:init"}
# The rule file a SessionStart hook prints into every agent run.
ALWAYS_ON = "always-on.md"
# The short rules a session run by hand is shown.
HAND_RUN = "hand-run.md"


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
    interview: bool = False,
    sign: Callable[[], None] = lambda: None,
) -> int:
    """Handle one hook event: a tool call, a typed command or the start of a session."""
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
    if role is not None and name != "SessionStart":
        # Not at the start of a session: that hook runs before the guard is installed.
        sign()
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
    if name in AFTER_EVENTS:
        return _after_call(event, role=role)
    code = _guarded(raw, stderr, role=role, project_dir=project_dir, interview=interview)
    if code == ALLOW and role is not None:
        # A team run has nobody to approve calls, so the guard approves what it allows.
        stdout.write(APPROVE + "\n")
    return code


def _guarded(
    raw: str, stderr: TextIO, *, role: str | None, project_dir: Path, interview: bool
) -> int:
    """Check one tool call, and block it if the check itself fails."""
    try:
        return run_hook(
            io.StringIO(raw), stderr, role=role, project_dir=project_dir, interview=interview
        )
    except Exception as error:  # fail closed on anything unexpected
        stderr.write(f"Harness guard failed ({error}); blocked.\n")
        box = environment().get(BOX_VARIABLE)
        if box:
            guard_failed(Path(box))
        return BLOCK


def _after_call(event: dict[str, Any], *, role: str | None) -> int:
    """Let the team's container run on after a tool call, if the step has one."""
    box = environment().get(BOX_VARIABLE)
    if role is not None and box:
        call_ended(Path(box), event)
    return ALLOW


def _expansion(event: dict[str, Any], stderr: TextIO, *, role: str | None) -> int:
    """Refuse a team step typed without a role, because it would run with no guard."""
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
    """Print the always-on rules into a team run, and the short rules into a hand-run session."""
    if role is None:
        return _hand_rules(stdout, stderr, project_dir=project_dir, rules_dir=rules_dir)
    if rules_dir is None:
        stderr.write(
            "Cannot find the always-on rules: set CLAUDE_PLUGIN_ROOT or VIDHI_RULES_DIR.\n"
        )
        return BLOCK
    try:
        rule = resolve_rule(ALWAYS_ON, rules_dir, settings_folder(project_dir))
    except RulesError as error:
        stderr.write(f"Cannot load the always-on rules: {error}\n")
        return BLOCK
    stdout.write(rule.text.rstrip() + "\n")
    return ALLOW


def _hand_rules(
    stdout: TextIO, stderr: TextIO, *, project_dir: Path, rules_dir: Path | None
) -> int:
    """Print the rules for a session run by hand, in a project that has the harness. A problem is
    only reported, so the person's session is never blocked."""
    settings = settings_folder(project_dir)
    if rules_dir is None or not (settings / ".harness" / "project.toml").is_file():
        return ALLOW
    try:
        rule = resolve_rule(HAND_RUN, rules_dir, settings)
    except RulesError as error:
        stderr.write(f"Cannot load the rules for a hand-run session: {error}\n")
        return ALLOW
    stdout.write(rule.text.rstrip() + "\n")
    return ALLOW


def leave_sign(environ: Mapping[str, str]) -> None:
    """Leave the file that tells harness-step that the guard was called in this run."""
    place = environ.get(GUARD_SIGN_VARIABLE)
    if place:
        Path(place).touch()


def _installed_launcher() -> str | None:
    """Install the hook launcher if needed. None when ready, else why not."""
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
    """Run the hook. Any unexpected error blocks the call."""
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
            interview=issues_by_command_only(),
            sign=lambda: leave_sign(os.environ),
        )
    except Exception as error:  # fail closed on anything unexpected
        sys.stderr.write(f"Harness guard failed ({error}); blocked.\n")
        code = BLOCK
    sys.exit(code)
