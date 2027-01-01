"""Finds the rules a role follows: the harness's own, replaced or extended by the project's."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

PROJECT_RULES = Path(".harness") / "rules"
EXTRA = ".extra.md"


class RulesError(Exception):
    """The rules cannot be resolved: a conflict, or a rule that is not there."""


@dataclass(frozen=True)
class Rule:
    """One resolved rule: its name (core/writing.md), where it came from, and its full text."""

    name: str
    source: str
    text: str


def resolve_rules(
    generic_dir: Path, project_root: Path, stack: tuple[str, ...], role: str
) -> list[Rule]:
    """All the rules a role follows in this project, core rules first."""
    if not generic_dir.is_dir():
        raise RulesError(f"The generic rules folder {generic_dir} does not exist.")
    project_dir = project_root / PROJECT_RULES
    names = set(_names(generic_dir, "core")) | set(_names(project_dir, "core"))
    names |= {f"roles/{role}.md"} & (
        set(_names(generic_dir, "roles")) | set(_names(project_dir, "roles"))
    )
    without = set(missing_stack(generic_dir, project_root, stack))
    names |= {f"stack/{name}.md" for name in stack if name not in without}
    return [_resolve_one(name, generic_dir, project_dir) for name in sorted(names)]


def missing_stack(generic_dir: Path, project_root: Path, stack: tuple[str, ...]) -> list[str]:
    """The technologies that have no rule file at all, neither the harness's nor the project's."""
    folders = (generic_dir, project_root / PROJECT_RULES)
    files = ("stack/{}.md", "stack/{}" + EXTRA)
    return [
        name
        for name in stack
        if not any((folder / file.format(name)).is_file() for folder in folders for file in files)
    ]


def no_rules_sentence(name: str) -> str:
    """The words that say a technology has no rules."""
    return f"No rules for {name}."


def resolve_rule(name: str, generic_dir: Path, project_root: Path) -> Rule:
    """One rule by name, with the project's changes applied."""
    return _resolve_one(name, generic_dir, project_root / PROJECT_RULES)


def _names(folder: Path, sub: str) -> list[str]:
    """The rule names in one rules sub-folder."""
    base = folder / sub
    if not base.is_dir():
        return []
    found = [f"{sub}/{path.name}" for path in base.glob("*.md") if not path.name.endswith(EXTRA)]
    extras = [f"{sub}/{path.name.removesuffix(EXTRA)}.md" for path in base.glob(f"*{EXTRA}")]
    return found + extras


def _resolve_one(name: str, generic_dir: Path, project_dir: Path) -> Rule:
    """The text of one rule. A project may replace it or add to it, but not both."""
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


def render(rules: list[Rule], without: list[str] | None = None) -> str:
    """Each rule under a heading that names where it came from, then each technology without."""
    parts = [f"## {rule.name} ({rule.source})\n\n{rule.text.rstrip()}\n" for rule in rules]
    parts += [f"{no_rules_sentence(name)}\n" for name in without or []]
    return "\n".join(parts)


def rules_hash(rules: list[Rule]) -> str:
    """Short hash of the resolved names and texts, recorded with every run."""
    digest = hashlib.sha256()
    for rule in rules:
        digest.update(rule.name.encode())
        digest.update(b"\0")
        digest.update(rule.text.encode())
        digest.update(b"\0")
    return digest.hexdigest()[:12]
