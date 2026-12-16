"""Project settings, read from .harness/project.toml.

The harness code names no project. Everything that belongs to one project (its id, repository,
protected paths, role areas, turn caps and models) comes from this file in that project's
repository.
"""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from vidhi.core.design_system import DesignSystemError, read_design_system
from vidhi.core.steps import STEP_ROLES

SETTINGS_FILE = Path(".harness") / "project.toml"
DEFAULT_ARCHITECTURE_PAGE = "docs/system/architecture.md"
DEFAULT_REVIEW_EVERY = 10

# Always forbidden to every role, whatever the project's list says. Without it, a project that
# leaves .claude/ out would let a role switch the guard off.
FLOOR = (".harness/", ".claude/", ".github/", "CLAUDE.md", ".env*")


class ProjectConfigError(Exception):
    """The project's settings are missing or invalid."""


@dataclass(frozen=True)
class Runner:
    """How to run one test file whose path starts with prefix.

    command runs in cwd (relative to the repository root); `{path}` in it is replaced by the test
    file's path relative to cwd. Used to prove a bug fix: the new test must fail before the fix.
    junit holds the extra arguments that make the command write a JUnit XML report, with `{junit}`
    standing for the report's path; the red check reads each new test's result from it. Empty means
    the runner cannot report, and the red check says so.
    """

    prefix: str
    cwd: str
    command: tuple[str, ...]
    junit: tuple[str, ...] = ()


@dataclass(frozen=True)
class StepModel:
    """The model one step runs on, and where that came from.

    source is "step" when the step has its own line under [models], "project" when it falls back
    to [project] model.
    """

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
    """A project's settings, validated, as the rest of the harness uses them.

    Frozen, so no check can loosen the settings it was given. forbidden already has the floor in
    front. stack names the language and framework rules to load; secrets adds files the guard never
    reads.
    """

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
    # The project's architecture page (the review reads it; a missing page is a finding), and after
    # how many merged PRs the harness reminds the owner that a review is due.
    architecture_page: str = DEFAULT_ARCHITECTURE_PAGE
    architecture_every: int = DEFAULT_REVIEW_EVERY

    def model_for(self, step: str) -> StepModel:
        """The model a step runs on: its own [models] line if it has one, else the project's.

        Why one place: the command line, the run's environment, the run record and the harness
        hash must all agree on the model, so they all ask here.
        """
        if step in self.models:
            return StepModel(self.models[step], "step", step)
        return StepModel(self.model, "project", step)


def load_project(root: Path) -> Project:
    """Read the project settings under root. Raises ProjectConfigError with a clear message."""
    path = root / SETTINGS_FILE
    if not path.is_file():
        raise ProjectConfigError(f"No {SETTINGS_FILE.as_posix()} found in {root}.")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ProjectConfigError(f"Cannot read {SETTINGS_FILE.as_posix()}: {error}") from error

    project = _table(data, "project")
    paths = _table(data, "paths")
    roles = _table(data, "roles")
    rules = data.get("rules", {})
    if not isinstance(rules, dict):
        raise ProjectConfigError("[rules] must be a table.")

    try:
        design_system = read_design_system(data.get("design", {}))
    except DesignSystemError as error:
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
        vidhi_version=_optional_text(project, "vidhi_version"),
        models=_models(data.get("models", {})),
        design_system=design_system,
        **_architecture_review(data.get("architecture-review", {})),
    )


def _role_writes(
    roles: dict[str, Any], design_system: tuple[str, ...]
) -> dict[str, tuple[str, ...]]:
    """Each role's write areas from [roles.<name>], with the design system added to the designer's.

    Why: the designer writes the design system when the owner approves a first system or an
    addition, so those files are reviewed on the spec PR like any other change. It gets nothing
    else, and no other role gets these paths. A project with no design system and no designer role
    adds no designer role, as before.
    """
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
    """A string setting that may be left out (empty then); any other type is an error.

    vidhi_version is optional to load, so older settings still work, but harness-doctor fails
    without it, because a project must name the version it uses.
    """
    value: object = table.get(key, "")
    if not isinstance(value, str):
        raise ProjectConfigError(f"{key} must be a string in {SETTINGS_FILE.as_posix()}.")
    return value


def _texts(table: dict[str, Any], key: str) -> tuple[str, ...]:
    """An optional list of strings (empty if absent), or ProjectConfigError naming the key.

    How: the loop collects items and breaks on the first non-string; the for-else returns only when
    the loop ended without a break. A value that is not a list skips the loop and falls through to
    the error too.
    """
    value: object = table.get(key, [])
    items: list[str] = []
    if isinstance(value, list):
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
    """The [[runners]] entries as Runner objects, or ProjectConfigError naming what is wrong.

    Optional: a project without runners gets an empty tuple, and the bug-fix regression check then
    reports that it has no way to run the test instead of passing it. An entry's junit list is
    optional too, but when given it must contain {junit}, or the report could never be found.
    """
    if not isinstance(value, list):
        raise ProjectConfigError("[[runners]] must be a list of tables.")
    runners: list[Runner] = []
    for item in cast(list[object], value):
        if not isinstance(item, dict):
            raise ProjectConfigError("Each [[runners]] entry must be a table.")
        table = cast(dict[str, Any], item)
        command = _texts(table, "command")
        if not command:
            # Without a command the regression check would have nothing to run (review B4).
            raise ProjectConfigError("Each [[runners]] entry needs a non-empty command list.")
        junit = _texts(table, "junit")
        if junit and not any("{junit}" in part for part in junit):
            raise ProjectConfigError("A [[runners]] junit list must contain {junit}.")
        runners.append(Runner(_text(table, "prefix"), _text(table, "cwd"), command, junit))
    return tuple(runners)


def _caps(value: object) -> dict[str, int]:
    """Turn caps per step ([caps] step = number), or ProjectConfigError naming the bad step.

    Checked one by one so that `implement = "60"` fails with a clear message instead of being
    converted silently, which the earlier int() call did. bool is refused on its own because in
    Python True is also an int, and a cap below 1 would stop a step before its first turn.
    """
    if not isinstance(value, dict):
        raise ProjectConfigError("[caps] must be a table of step = number.")
    caps: dict[str, int] = {}
    for step, turns in cast(dict[str, object], value).items():
        if isinstance(turns, bool) or not isinstance(turns, int) or turns < 1:
            raise ProjectConfigError(f"[caps] {step} must be a whole number from 1.")
        caps[step] = turns
    return caps


def _models(value: object) -> dict[str, str]:
    """The model per step ([models] step = "model"), or ProjectConfigError naming the bad setting.

    Why so strict: a typo in a step name would otherwise be ignored and that step would quietly
    run on the project's model, and an empty model would only fail later inside Claude. Both
    messages list the valid steps, so the fix is plain from the message alone. The model text is
    not checked against a list: Claude Code's model names change between its releases, and a name
    it refuses is reported when the step runs.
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


def _architecture_review(value: object) -> dict[str, Any]:
    """The [architecture-review] table as Project fields: page and remind_after, both optional.

    remind_after must be a whole number of 1 or more (a flag such as true is not one), so a typo
    cannot switch the reminder off by accident or make it fire on every merge.
    """
    if not isinstance(value, dict):
        raise ProjectConfigError("[architecture-review] must be a table.")
    table = cast(dict[str, Any], value)
    found: dict[str, Any] = {}
    if "page" in table:
        found["architecture_page"] = _text(table, "page")
    if "remind_after" in table:
        every = table["remind_after"]
        if isinstance(every, bool) or not isinstance(every, int) or every < 1:
            raise ProjectConfigError("[architecture-review] remind_after must be 1 or more.")
        found["architecture_every"] = every
    return found
