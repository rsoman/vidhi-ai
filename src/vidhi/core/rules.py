"""Rule resolution and `harness-rules show <role>` (spec 001 AC5 to AC8, AC10; ADR 0001 sec. 4).

Generic rules live in the plugin's rules/ folder: core/*.md for every role, roles/<role>.md for one
role, stack/<name>.md for each language or framework the project names in [rules] stack. A
project's .harness/rules/ uses the same names: <name>.md replaces the generic rule, <name>.extra.md
is added after it. Both at once is an error, never a guess.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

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
