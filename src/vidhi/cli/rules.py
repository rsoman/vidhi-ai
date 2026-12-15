"""`harness-rules show <role> [--step]`: prints the rules a role works under, with their hash.

The skills and agents call it to load their rules; the rule resolution itself is vidhi.core.rules.
"""

import sys
from pathlib import Path
from typing import TextIO

from vidhi.config.env import generic_dir, project_dir, run_role
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.rules import RulesError, render, resolve_rules, rules_hash

USAGE = "usage: harness-rules show <role> [--step]\n"
# The flag each step skill passes: the rules load only inside that step's own role.
STEP_FLAG = "--step"


# Exempt from the argument limit: the streams and folders are passed in so tests can run the
# command without a real process; the folders are named at every call.
def run_cli(  # noqa: PLR0913
    argv: list[str],
    out: TextIO,
    err: TextIO,
    *,
    generic_dir: Path | None,
    project_root: Path,
    role: str | None = None,
) -> int:
    """The `harness-rules show <role> [--step]` command, with its streams and the run's role
    (HARNESS_ROLE) passed in so tests can set them.

    Why --step: every step skill's first command is `harness-rules show <its role> --step`. It
    loads the agent's rules and, in the same call, refuses when the run's role is not that role,
    so a step started without harness-step stops even if the plugin's hook did not fire (spec 001
    AC29). Without the flag the owner can list any role's rules from their own session (AC8).

    Exit codes: 2 for a usage error, 1 for the wrong role, a missing generic folder, an unknown
    role, bad settings or a rule conflict, 0 with the rules and their hash. An unknown role is an
    error, not an empty set, so a typo cannot quietly give an agent only the core rules.
    """
    if len(argv) not in (2, 3) or argv[0] != "show" or argv[2:] not in ([], [STEP_FLAG]):
        err.write(USAGE)
        return 2
    if argv[2:] == [STEP_FLAG] and role != argv[1]:
        err.write(
            f"This is a team step for the {argv[1]} role, but the run's role is "
            f"{role or 'not set'}. Start this step with harness-step, which sets the role and "
            "the guard.\n"
        )
        return 1
    if generic_dir is None:
        err.write("Cannot find the generic rules: set CLAUDE_PLUGIN_ROOT or VIDHI_RULES_DIR.\n")
        return 1
    try:
        project = load_project(project_root)
        if argv[1] not in project.role_writes:
            known = ", ".join(sorted(project.role_writes))
            raise RulesError(f"Unknown role '{argv[1]}'. Roles in this project: {known}.")
        rules = resolve_rules(generic_dir, project_root, project.stack, argv[1])
    except (ProjectConfigError, RulesError) as error:
        err.write(f"{error}\n")
        return 1
    out.write(render(rules))
    out.write(f"\nrules-hash: {rules_hash(rules)}\n")
    return 0


def main() -> None:
    """Console entry point `harness-rules`. The project is CLAUDE_PROJECT_DIR when Claude Code runs
    it, else the current folder.
    """
    sys.exit(
        run_cli(
            sys.argv[1:],
            sys.stdout,
            sys.stderr,
            generic_dir=generic_dir(),
            project_root=project_dir(),
            role=run_role(),
        )
    )
