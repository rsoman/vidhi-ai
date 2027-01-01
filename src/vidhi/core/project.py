"""Reads a project's settings from .harness/project.toml."""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from vidhi.core.architecture_settings import (
    DEFAULT_PAGE,
    ArchitectureSettingsError,
    read_architecture_settings,
)
from vidhi.core.design_system import DesignSystemError, read_design_system
from vidhi.core.runners import Runner, read_runners
from vidhi.core.settings_file import SETTINGS_FILE
from vidhi.core.settings_values import (
    IMAGE_NAME,
    ProjectConfigError,
    image_name,
    optional_text,
    required_text,
    text_list,
)
from vidhi.core.steps import STEP_ROLES

__all__ = [
    "FLOOR",
    "IMAGE_NAME",
    "SETTINGS_FILE",
    "Project",
    "ProjectConfigError",
    "Runner",
    "StepModel",
    "load_project",
    "parse_project",
]

FLOOR = (".harness/", ".claude/", ".github/", "CLAUDE.md", ".env*")


@dataclass(frozen=True)
class StepModel:
    """The model a step runs on, and whether it was set for the step or for the whole project."""

    name: str
    source: str
    step: str

    @property
    def setting(self) -> str:
        """The setting the model came from, as a person finds it in the file, for messages:
        "[models] review" or "[project] model"."""
        return "[project] model" if self.source == "project" else f"[models] {self.step}"


@dataclass(frozen=True)
class Project:
    """A project's settings, checked and ready to use. They cannot be changed after loading."""

    root: Path
    id: str
    repository: str
    owner_variable: str
    model: str
    forbidden: tuple[str, ...]
    owner_only: tuple[str, ...]
    tests: tuple[str, ...]
    role_writes: dict[str, tuple[str, ...]]
    caps: dict[str, int]
    stack: tuple[str, ...] = ()
    secrets: tuple[str, ...] = ()
    runners: tuple[Runner, ...] = ()
    vidhi_version: str = ""
    # Steps that run on another model than `model`: step name to model ([models]).
    models: dict[str, str] = field(default_factory=dict[str, str])
    # Where the project's design system lives: tokens, components, patterns and the visual-language
    # record, as files or folders in the repository ([design] system). Empty means it has none.
    design_system: tuple[str, ...] = ()
    # The project's architecture page (the review reads it; a missing page is a finding).
    architecture_page: str = DEFAULT_PAGE
    # The names of the project's own checks that must pass before merge, such as its test suite.
    required_checks: tuple[str, ...] = ()
    # "off" when the owner chose to keep a repository whose plan has no branch rules.
    branch_rules: str = ""
    # The container image the tests run in, unless a runner names its own ([tests] image).
    test_image: str = ""
    # The websites a team run on GitHub may reach ([network] allowed). Empty means none.
    allowed_sites: tuple[str, ...] = ()
    # Folders and files outside the project that this run may write. Set by the hook, not by the
    # settings file.
    outside_writes: tuple[Path, ...] = ()

    def model_for(self, step: str) -> StepModel:
        """The model a step runs on: its own if set, else the project's."""
        if step in self.models:
            return StepModel(self.models[step], "step", step)
        return StepModel(self.model, "project", step)


def load_project(root: Path, *, settings: Path | None = None) -> Project:
    """Read the settings of the project at root, from another folder when one is given. Raises
    ProjectConfigError with a clear message."""
    path = (settings or root) / SETTINGS_FILE
    if not path.is_file():
        raise ProjectConfigError(f"No {SETTINGS_FILE.as_posix()} found in {path.parents[1]}.")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ProjectConfigError(f"Cannot read {SETTINGS_FILE.as_posix()}: {error}") from error
    return parse_project(text, root)


def parse_project(text: str, root: Path) -> Project:
    """Check the text of the project settings and turn it into a Project rooted at root."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ProjectConfigError(f"Cannot read {SETTINGS_FILE.as_posix()}: {error}") from error

    project = _table(data, "project")
    paths = _table(data, "paths")
    roles = _table(data, "roles")
    rules = data.get("rules", {})
    if not isinstance(rules, dict):
        raise ProjectConfigError("[rules] must be a table.")
    tests = data.get("tests", {})
    if not isinstance(tests, dict):
        raise ProjectConfigError("[tests] must be a table.")

    try:
        design_system = read_design_system(data.get("design", {}))
        architecture = read_architecture_settings(data.get("architecture-review", {}))
    except (DesignSystemError, ArchitectureSettingsError) as error:
        raise ProjectConfigError(str(error)) from error
    return Project(
        root=root,
        id=required_text(project, "id"),
        repository=required_text(project, "repository"),
        owner_variable=required_text(project, "owner_variable"),
        model=required_text(project, "model"),
        forbidden=_with_floor(text_list(paths, "forbidden")),
        owner_only=text_list(paths, "owner_only"),
        tests=text_list(paths, "tests"),
        role_writes=_role_writes(roles, design_system),
        stack=text_list(rules, "stack"),  # pyright: ignore[reportUnknownArgumentType]
        secrets=text_list(paths, "secrets"),
        caps=_caps(data.get("caps", {})),
        runners=read_runners(data.get("runners", [])),
        # May be left out so older settings still load; harness-doctor fails without it.
        vidhi_version=optional_text(project, "vidhi_version"),
        required_checks=text_list(project, "required_checks"),
        branch_rules=optional_text(project, "branch_rules"),
        models=_models(data.get("models", {})),
        test_image=image_name(tests),  # pyright: ignore[reportUnknownArgumentType]
        allowed_sites=text_list(_optional(data, "network"), "allowed"),
        design_system=design_system,
        **architecture,
    )


def _role_writes(
    roles: dict[str, Any], design_system: tuple[str, ...]
) -> dict[str, tuple[str, ...]]:
    """The folders each role may write to, with the design system added for the designer."""
    writes = {name: text_list(_table(roles, name), "write") for name in roles}
    if design_system:
        writes["designer"] = writes.get("designer", ()) + tuple(
            path for path in design_system if path not in writes.get("designer", ())
        )
    return writes


def _optional(data: dict[str, Any], key: str) -> dict[str, Any]:
    """A [table] that may be left out."""
    return _table(data, key) if key in data else {}


def _table(data: dict[str, Any], key: str) -> dict[str, Any]:
    """A required [table] from the settings, or ProjectConfigError naming it."""
    value = data.get(key)
    if not isinstance(value, dict):
        raise ProjectConfigError(f"[{key}] is missing from {SETTINGS_FILE.as_posix()}.")
    return value  # pyright: ignore[reportUnknownVariableType]


def _with_floor(forbidden: tuple[str, ...]) -> tuple[str, ...]:
    """The floor first, then the project's own entries, without repeats."""
    return FLOOR + tuple(entry for entry in forbidden if entry not in FLOOR)


def _caps(value: object) -> dict[str, int]:
    """The turn limit of each step, which must be a whole number of at least 1."""
    if not isinstance(value, dict):
        raise ProjectConfigError("[caps] must be a table of step = number.")
    caps: dict[str, int] = {}
    for step, turns in cast(dict[str, object], value).items():
        if isinstance(turns, bool) or not isinstance(turns, int) or turns < 1:
            raise ProjectConfigError(f"[caps] {step} must be a whole number from 1.")
        caps[step] = turns
    return caps


def _models(value: object) -> dict[str, str]:
    """The model for each step. A misspelt step or an empty name is an error, so it is not silently
    ignored.
    """
    valid = f"Valid steps: {', '.join(sorted(STEP_ROLES))}."
    if not isinstance(value, dict):
        raise ProjectConfigError(f'[models] must be a table of step = "model". {valid}')
    models: dict[str, str] = {}
    for step, model in cast(dict[str, object], value).items():
        if step not in STEP_ROLES:
            raise ProjectConfigError(f"[models] {step} is not a step. {valid}")
        if not isinstance(model, str) or not model.strip():
            raise ProjectConfigError(
                f"[models] {step} must name a model, or leave the step out to use "
                f"[project] model. {valid}"
            )
        models[step] = model
    return models
