"""Rule resolution (spec 001 AC5 to AC8 and AC10, ADR 0001 section 4). Stub: not built yet."""

from dataclasses import dataclass
from pathlib import Path


class RulesError(Exception):
    """The rules cannot be resolved: a conflict or a missing language rule."""


@dataclass(frozen=True)
class Rule:
    name: str
    source: str
    text: str


def resolve_rules(
    generic_dir: Path, project_root: Path, languages: tuple[str, ...], role: str
) -> list[Rule]:
    raise NotImplementedError


def render(rules: list[Rule]) -> str:
    raise NotImplementedError


def rules_hash(rules: list[Rule]) -> str:
    raise NotImplementedError


def run_cli(
    argv: list[str], out: object, err: object, *, generic_dir: Path | None, project_root: Path
) -> int:
    raise NotImplementedError
