"""PreToolUse hook entry point (plan "Guardrails").

Thin wrapper: reads the tool call from stdin, asks guard.decide, and exits 0 (allow) or 2
(block, with the reason on stderr). Claude Code treats exit code 1 as non-blocking, so every
error path exits 2: when in doubt, block (AC29).
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, TextIO

from vidhi.guard import decide
from vidhi.project import ProjectConfigError, load_project

# Claude Code hook exit codes: 0 lets the call through, 2 blocks it (1 would not block).
ALLOW = 0
BLOCK = 2


def run_hook(stdin: TextIO, stderr: TextIO, *, role: str | None, project_dir: Path) -> int:
    """Run the guard for one tool call and return the process exit code.

    Why it takes stdin, stderr, role and folder as parameters instead of reading them itself: tests
    can pass in-memory streams and a temp folder, with no environment variables to set or restore.

    How: no role means a person's own session, so allow at once. Then read the JSON Claude Code
    sends ({"tool_name": ..., "tool_input": {...}}), load the project's settings, and ask
    guard.decide. Every failure on the way (bad JSON, missing settings) blocks with a reason, never
    allows (AC29).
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


def run_event(
    stdin: TextIO,
    stdout: TextIO,
    stderr: TextIO,
    *,
    role: str | None,
    project_dir: Path,
    rules_dir: Path | None,
) -> int:
    """Not built yet (red, port 7 row 2)."""
    raise NotImplementedError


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
        code = run_hook(sys.stdin, sys.stderr, role=role, project_dir=project_dir)
    except Exception as error:  # fail closed on anything unexpected
        sys.stderr.write(f"Harness guard failed ({error}); blocked.\n")
        code = BLOCK
    sys.exit(code)
