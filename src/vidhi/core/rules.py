"""Rule resolution and `harness-rules show <role>` (spec 001 AC5 to AC8, AC10; ADR 0001 sec. 4).

Generic rules live in the plugin's rules/ folder: core/*.md for every role, roles/<role>.md for one
role, stack/<name>.md for each language or framework the project names in [rules] stack. A
project's .harness/rules/ uses the same names: <name>.md replaces the generic rule, <name>.extra.md
is added after it. Both at once is an error, never a guess.
"""

import hashlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from vidhi.core.project import ProjectConfigError, load_project

PROJECT_RULES = Path(".harness") / "rules"
EXTRA = ".extra.md"


class RulesError(Exception):
    """The rules cannot be resolved: a conflict or a missing language rule."""


@dataclass(frozen=True)
class Rule:
    """One resolved rule: its name (core/writing.md), where it came from, and its full text."""

    name: str
    source: str
    text: str


def resolve_rules(
    generic_dir: Path, project_root: Path, stack: tuple[str, ...], role: str
) -> list[Rule]:
    """The rules a role follows in this project, sorted by name.

    Core rules come first, then roles/<role>.md, then stack/<name>.md: plain name order, so
    stack rules are listed alphabetically, not in the order the project names them.
    """
    if not generic_dir.is_dir():
        raise RulesError(f"The generic rules folder {generic_dir} does not exist.")
    project_dir = project_root / PROJECT_RULES
    names = set(_names(generic_dir, "core")) | set(_names(project_dir, "core"))
    names |= {f"roles/{role}.md"} & (
        set(_names(generic_dir, "roles")) | set(_names(project_dir, "roles"))
    )
    names |= {f"stack/{name}.md" for name in stack}
    return [_resolve_one(name, generic_dir, project_dir) for name in sorted(names)]


def resolve_rule(name: str, generic_dir: Path, project_root: Path) -> Rule:
    """One rule by name, with the same project layering as every other rule (spec 001 AC6, AC7).

    Used for rules outside core, roles and stack, such as always-on.md, which the SessionStart hook
    prints into every agent run (AC9).
    """
    return _resolve_one(name, generic_dir, project_root / PROJECT_RULES)


def _names(folder: Path, sub: str) -> list[str]:
    """The rule names in one sub-folder (core, roles or stack) of a rules folder.

    An extra file counts as its base name (core/x.extra.md -> core/x.md), so a project can extend a
    generic rule without also copying it. A missing folder simply has no names.
    """
    base = folder / sub
    if not base.is_dir():
        return []
    found = [f"{sub}/{path.name}" for path in base.glob("*.md") if not path.name.endswith(EXTRA)]
    extras = [f"{sub}/{path.name.removesuffix(EXTRA)}.md" for path in base.glob(f"*{EXTRA}")]
    return found + extras


def _resolve_one(name: str, generic_dir: Path, project_dir: Path) -> Rule:
    """Resolve one rule name to its text and source (spec 001 AC6, AC7).

    How: a project file with the same name replaces the generic rule; a project .extra.md is
    appended after it. Both at once, an extra with nothing to extend, or no rule anywhere are errors
    that name the rule, because guessing which one wins would silently change what an agent follows.
    """
    generic = generic_dir / name
    replace = project_dir / name
    extra = project_dir / (name.removesuffix(".md") + EXTRA)
    if replace.is_file() and extra.is_file():
        stem = name.removesuffix(".md")
        raise RulesError(
            f"Project rule {stem} is both replaced ({stem}.md) and extended ({stem}{EXTRA}); "
            "keep one."
        )
    if replace.is_file():
        return Rule(name, "project", _read(replace))
    if not generic.is_file():
        where = f"{generic_dir} or {project_dir}"
        if extra.is_file():
            raise RulesError(f"{name} has a project extra but no rule to extend in {where}.")
        raise RulesError(f"No rule {name} in {where}.")
    if extra.is_file():
        return Rule(name, "generic + project extra", _read(generic) + "\n" + _read(extra))
    return Rule(name, "generic", _read(generic))


def _read(path: Path) -> str:
    """Read a rule file as UTF-8, whatever the platform's default encoding (Windows)."""
    return path.read_text(encoding="utf-8")


def render(rules: list[Rule]) -> str:
    """Each rule under a heading that names where it came from."""
    return "\n".join(f"## {rule.name} ({rule.source})\n\n{rule.text.rstrip()}\n" for rule in rules)


def rules_hash(rules: list[Rule]) -> str:
    """Short hash of the resolved names and texts, recorded with every run (AC10)."""
    digest = hashlib.sha256()
    for rule in rules:
        digest.update(rule.name.encode())
        digest.update(b"\0")
        digest.update(rule.text.encode())
        digest.update(b"\0")
    return digest.hexdigest()[:12]


USAGE = "usage: harness-rules show <role> [--step]\n"
# The flag each step skill passes: the rules load only inside that step's own role (AC29).
STEP_FLAG = "--step"


def run_cli(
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


def generic_dir() -> Path | None:
    """Where the generic rules are, or None (the caller says what to set).

    In order: VIDHI_RULES_DIR (tests, or a maintainer trying a rules change); the plugin's own
    rules/ folder from CLAUDE_PLUGIN_ROOT (set for hooks); the copy built into the package (the
    wheel bundles rules/ as vidhi/_rules, see pyproject.toml), which a Bash call inside a skill
    uses, since Claude Code may not set CLAUDE_PLUGIN_ROOT there; and in a development checkout,
    where the package is installed in place without that copy, the repository's own rules/.
    All of them hold the same files for one version.
    """
    if os.environ.get("VIDHI_RULES_DIR"):
        return Path(os.environ["VIDHI_RULES_DIR"])
    if os.environ.get("CLAUDE_PLUGIN_ROOT"):
        return Path(os.environ["CLAUDE_PLUGIN_ROOT"]) / "rules"
    # This module sits one folder below the package root (vidhi/<layer>/), so go up twice.
    package = Path(__file__).resolve().parents[1]
    for folder in (package / "_rules", package.parents[1] / "rules"):
        if folder.is_dir():
            return folder
    return None


def main() -> None:
    """Console entry point `harness-rules`. The project is CLAUDE_PROJECT_DIR when Claude Code runs
    it, else the current folder.
    """
    project_root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())
    sys.exit(
        run_cli(
            sys.argv[1:],
            sys.stdout,
            sys.stderr,
            generic_dir=generic_dir(),
            project_root=project_root,
            role=os.environ.get("HARNESS_ROLE") or None,
        )
    )
