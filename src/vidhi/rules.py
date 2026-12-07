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

from vidhi.project import ProjectConfigError, load_project

PROJECT_RULES = Path(".harness") / "rules"
EXTRA = ".extra.md"


class RulesError(Exception):
    """The rules cannot be resolved: a conflict or a missing language rule."""


@dataclass(frozen=True)
class Rule:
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


def _names(folder: Path, sub: str) -> list[str]:
    base = folder / sub
    if not base.is_dir():
        return []
    found = [f"{sub}/{path.name}" for path in base.glob("*.md") if not path.name.endswith(EXTRA)]
    extras = [f"{sub}/{path.name.removesuffix(EXTRA)}.md" for path in base.glob(f"*{EXTRA}")]
    return found + extras


def _resolve_one(name: str, generic_dir: Path, project_dir: Path) -> Rule:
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


USAGE = "usage: harness-rules show <role>\n"


def run_cli(
    argv: list[str], out: TextIO, err: TextIO, *, generic_dir: Path | None, project_root: Path
) -> int:
    if len(argv) != 2 or argv[0] != "show":
        err.write(USAGE)
        return 2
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


def _generic_dir() -> Path | None:
    if os.environ.get("VIDHI_RULES_DIR"):
        return Path(os.environ["VIDHI_RULES_DIR"])
    if os.environ.get("CLAUDE_PLUGIN_ROOT"):
        return Path(os.environ["CLAUDE_PLUGIN_ROOT"]) / "rules"
    return None


def main() -> None:
    project_root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())
    sys.exit(
        run_cli(
            sys.argv[1:],
            sys.stdout,
            sys.stderr,
            generic_dir=_generic_dir(),
            project_root=project_root,
        )
    )
