"""Reads a project's settings from .harness/project.toml."""

import re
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
from vidhi.core.steps import STEP_ROLES

SETTINGS_FILE = Path(".harness") / "project.toml"

# Always forbidden to every role, whatever the project's list says. Without it, a project that
# leaves .claude/ out would let a role switch the guard off.
# An image name, with or without its digest. Nothing that docker could read as an option or
# that could start a new line in a log.
IMAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:-]*(@sha256:[0-9a-f]{64})?")

FLOOR = (".harness/", ".claude/", ".github/", "CLAUDE.md", ".env*")


class ProjectConfigError(Exception):
    """The project's settings are missing or invalid."""


@dataclass(frozen=True)
class Runner:
    """How to run one test file. junit holds the extra words that make it write a report."""

    prefix: str
    cwd: str
    command: tuple[str, ...]
    junit: tuple[str, ...] = ()
    # Only used where tests run in a container: its own image, and what to install first.
    image: str = ""
    install: tuple[str, ...] = ()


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
    # The container image the tests run in, unless a runner names its own ([tests] image).
    test_image: str = ""

    def model_for(self, step: str) -> StepModel:
        """The model a step runs on: its own if set, else the project's."""
        if step in self.models:
            return StepModel(self.models[step], "step", step)
        return StepModel(self.model, "project", step)


def load_project(root: Path) -> Project:
    """Read the project settings under root. Raises ProjectConfigError with a clear message."""
    path = root / SETTINGS_FILE
    if not path.is_file():
        raise ProjectConfigError(f"No {SETTINGS_FILE.as_posix()} found in {root}.")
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
        id=_text(project, "id"),
        repository=_text(project, "repository"),
        owner_variable=_text(project, "owner_variable"),
        model=_text(project, "model"),
        forbidden=_with_floor(_texts(paths, "forbidden")),
        owner_only=_texts(paths, "owner_only"),
        tests=_texts(paths, "tests"),
        role_writes=_role_writes(roles, design_system),
        stack=_texts(rules, "stack"),  # pyright: ignore[reportUnknownArgumentType]
        secrets=_texts(paths, "secrets"),
        caps=_caps(data.get("caps", {})),
        runners=_runners(data.get("runners", [])),
        # May be left out so older settings still load; harness-doctor fails without it.
        vidhi_version=_optional_text(project, "vidhi_version"),
        required_checks=_texts(project, "required_checks"),
        models=_models(data.get("models", {})),
        test_image=_image(tests),  # pyright: ignore[reportUnknownArgumentType]
        design_system=design_system,
        **architecture,
    )


def _role_writes(
    roles: dict[str, Any], design_system: tuple[str, ...]
) -> dict[str, tuple[str, ...]]:
    """The folders each role may write to, with the design system added for the designer."""
    writes = {name: _texts(_table(roles, name), "write") for name in roles}
    if design_system:
        writes["designer"] = writes.get("designer", ()) + tuple(
            path for path in design_system if path not in writes.get("designer", ())
        )
    return writes


def _table(data: dict[str, Any], key: str) -> dict[str, Any]:
    """A required [table] from the settings, or ProjectConfigError naming it."""
    value = data.get(key)
    if not isinstance(value, dict):
        raise ProjectConfigError(f"[{key}] is missing from {SETTINGS_FILE.as_posix()}.")
    return value  # pyright: ignore[reportUnknownVariableType]


def _text(table: dict[str, Any], key: str) -> str:
    """A required non-empty string value, or ProjectConfigError naming the key."""
    value = table.get(key)
    if not isinstance(value, str) or not value:
        raise ProjectConfigError(f"{key} must be a non-empty string in {SETTINGS_FILE.as_posix()}.")
    return value


def _optional_text(table: dict[str, Any], key: str) -> str:
    """A text setting that may be left out."""
    value: object = table.get(key, "")
    if not isinstance(value, str):
        raise ProjectConfigError(f"{key} must be a string in {SETTINGS_FILE.as_posix()}.")
    return value


def _image(table: dict[str, Any]) -> str:
    """A container image name that may be left out."""
    image = _optional_text(table, "image")
    if image and not IMAGE_NAME.fullmatch(image):
        raise ProjectConfigError(f"image must be an image name in {SETTINGS_FILE.as_posix()}.")
    return image


def _texts(table: dict[str, Any], key: str) -> tuple[str, ...]:
    """An optional list of text settings, or an error naming the setting."""
    value: object = table.get(key, [])
    items: list[str] = []
    if isinstance(value, list):
        # The else below the loop runs only when every item was text.
        for item in value:  # pyright: ignore[reportUnknownVariableType]
            if not isinstance(item, str):
                break
            items.append(item)
        else:
            return tuple(items)
    raise ProjectConfigError(f"{key} must be a list of strings in {SETTINGS_FILE.as_posix()}.")


def _with_floor(forbidden: tuple[str, ...]) -> tuple[str, ...]:
    """The floor first, then the project's own entries, without repeats."""
    return FLOOR + tuple(entry for entry in forbidden if entry not in FLOOR)


def _runners(value: object) -> tuple[Runner, ...]:
    """The test runners in the settings, or an error saying what is wrong."""
    if not isinstance(value, list):
        raise ProjectConfigError("[[runners]] must be a list of tables.")
    runners: list[Runner] = []
    for item in cast(list[object], value):
        if not isinstance(item, dict):
            raise ProjectConfigError("Each [[runners]] entry must be a table.")
        table = cast(dict[str, Any], item)
        command = _texts(table, "command")
        if not command:
            # Without a command the regression check would have nothing to run.
            raise ProjectConfigError("Each [[runners]] entry needs a non-empty command list.")
        junit = _texts(table, "junit")
        if junit and not any("{junit}" in part for part in junit):
            raise ProjectConfigError("A [[runners]] junit list must contain {junit}.")
        prefix, cwd = _text(table, "prefix"), _text(table, "cwd")
        install = _texts(table, "install")
        runners.append(Runner(prefix, cwd, command, junit, _image(table), install))
    return tuple(runners)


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
