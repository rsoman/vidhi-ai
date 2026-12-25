"""The kinds of test a project names in its settings, and how each one is run and judged."""

import re
from dataclasses import dataclass, field
from typing import Any, cast

from vidhi.core.service_settings import Service, read_services
from vidhi.core.settings_values import (
    ProjectConfigError,
    image_name,
    optional_text,
    required_text,
    text_list,
)

# What a kind of test that says nothing is taken to mean: the Python and TypeScript tools.
DEFAULT_FILES = ("test_*.py", "*.test.ts", "*.test.tsx")
DEFAULT_TYPES = ("AssertionError", "NotImplementedError")
# Python's tool writes no kind of failure, so its messages are matched too.
DEFAULT_MESSAGES = ("AssertionError", "NotImplementedError", "assert ", "expected ")
# Sign-ins, and the values the harness sets itself. A setting may not give any of these to a test.
REFUSED_NAMES = frozenset(
    [
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "VIDHI_AGENT_TOKEN",
        "VIDHI_AGENT_KEY",
        "PATH",
        "HOME",
        "USERPROFILE",
    ]
)
VALUE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
REPORT_PLACE = "{junit}"


@dataclass(frozen=True)
class Runner:
    """One kind of test: where it lives, how to run a file of it, and what a good failure looks
    like. junit holds the extra words that make the tool write a report."""

    prefix: str
    cwd: str
    command: tuple[str, ...]
    junit: tuple[str, ...] = ()
    # Only used where tests run in a container: its own image, and what to install first.
    image: str = ""
    install: tuple[str, ...] = ()
    name: str = ""
    files: tuple[str, ...] = DEFAULT_FILES
    expected_types: tuple[str, ...] = DEFAULT_TYPES
    expected_messages: tuple[str, ...] = DEFAULT_MESSAGES
    # Whether a failure the tool reports as an error can be a good one.
    errors_expected: bool = False
    # Fixed values given to the tests, as names and text.
    env: dict[str, str] = field(default_factory=dict[str, str], hash=False)
    services: tuple[Service, ...] = ()

    @property
    def label(self) -> str:
        """What a message calls this kind of test."""
        return self.name or f"tests in {self.prefix}"

    @property
    def writes_report(self) -> bool:
        """Whether the settings say where the report goes."""
        return any(REPORT_PLACE in part for part in (*self.junit, *self.env.values()))


def read_runners(value: object) -> tuple[Runner, ...]:
    """The kinds of test in the settings, or an error saying what is wrong."""
    if not isinstance(value, list):
        raise ProjectConfigError("[[runners]] must be a list of tables.")
    return tuple(_runner(item) for item in cast(list[object], value))


def _runner(item: object) -> Runner:
    """One checked kind of test."""
    if not isinstance(item, dict):
        raise ProjectConfigError("Each [[runners]] entry must be a table.")
    table = cast(dict[str, Any], item)
    command = text_list(table, "command")
    if not command:
        # Without a command the regression check would have nothing to run.
        raise ProjectConfigError("Each [[runners]] entry needs a non-empty command list.")
    errors = table.get("errors_expected", False)
    if not isinstance(errors, bool):
        raise ProjectConfigError("errors_expected must be true or false.")
    runner = Runner(
        required_text(table, "prefix"),
        required_text(table, "cwd"),
        command,
        junit=text_list(table, "junit"),
        image=image_name(table),
        install=text_list(table, "install"),
        name=optional_text(table, "name"),
        files=_list_or(table, "files", DEFAULT_FILES),
        expected_types=_list_or(table, "expected_types", DEFAULT_TYPES),
        expected_messages=_list_or(table, "expected_messages", DEFAULT_MESSAGES),
        errors_expected=errors,
        env=_env(table.get("env", {})),
        services=read_services(table.get("services", []), _env),
    )
    if runner.junit and not runner.writes_report:
        raise ProjectConfigError("A [[runners]] junit list or env value must contain {junit}.")
    return runner


def _list_or(table: dict[str, Any], key: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """The list in the settings, or the default when the setting is left out. An empty list is
    kept, so that the health check can name it."""
    return text_list(table, key) if key in table else default


def _env(value: object) -> dict[str, str]:
    """The fixed values for the tests, refusing any name that is not allowed."""
    if not isinstance(value, dict):
        raise ProjectConfigError("env must be a table of name = text.")
    found: dict[str, str] = {}
    for name, text in cast(dict[str, object], value).items():
        if name.upper() in REFUSED_NAMES:
            raise ProjectConfigError(
                f'The test setting "{name}" is not allowed: a test is never given a sign-in. '
                "Remove it from the project settings."
            )
        if not VALUE_NAME.fullmatch(name) or not isinstance(text, str) or "\0" in text:
            raise ProjectConfigError(f'env "{name}" must be a name with a text value.')
        found[name] = text
    return found
