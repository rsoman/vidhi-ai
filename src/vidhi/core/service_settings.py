"""The services a kind of test talks to while it runs, such as a database."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, cast

from vidhi.core.settings_values import (
    ProjectConfigError,
    image_name,
    required_text,
    text_list,
)

# Reads and checks a table of fixed values.
EnvReader = Callable[[object], dict[str, str]]
SERVICE_NAME = re.compile(r"[A-Za-z0-9_.-]+")


@dataclass(frozen=True)
class Service:
    """One service: its image, the values it starts with and the command that says it is ready."""

    name: str
    image: str
    env: tuple[tuple[str, str], ...]
    ready: tuple[str, ...]


def read_services(value: object, read_env: EnvReader) -> tuple[Service, ...]:
    """The services of one kind of test, or an error saying what is wrong."""
    if not isinstance(value, list):
        raise ProjectConfigError("[[runners.services]] must be a list of tables.")
    services = tuple(_service(item, read_env) for item in cast(list[object], value))
    names = [service.name for service in services]
    if len(set(names)) != len(names):
        raise ProjectConfigError("Two [[runners.services]] of one kind of test have one name.")
    return services


def _service(item: object, read_env: EnvReader) -> Service:
    """One checked service."""
    if not isinstance(item, dict):
        raise ProjectConfigError("Each [[runners.services]] entry must be a table.")
    table = cast(dict[str, Any], item)
    name = required_text(table, "name")
    image = image_name(table)
    ready = text_list(table, "ready")
    if not SERVICE_NAME.fullmatch(name) or not image or not ready:
        raise ProjectConfigError(
            f'The service "{name}" needs a plain name, an image and a ready command.'
        )
    return Service(name, image, tuple(read_env(table.get("env", {})).items()), ready)
