"""Where the agent App is written down: on this computer and in the repository's variables."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from vidhi.adapters.github_cli import reason
from vidhi.core.guided_setup import StepFailed
from vidhi.services.github_settings import (
    APP_ID_VARIABLE,
    SLUG_VARIABLE,
    Change,
    apply,
    variable_change,
)
from vidhi.services.guided_setup.context import APP_ID, KEY_FILE, NOT_FOUND, Context


def computer_app(context: Context) -> dict[str, str]:
    """The computer's key file and App ID, or nothing when either cannot be used."""
    saved = context.saved()
    key, app_id = saved.get(KEY_FILE, "").strip(), saved.get(APP_ID, "").strip()
    if app_id.isdigit() and usable_key(context, key):
        return {KEY_FILE: key, APP_ID: app_id}
    return {}


def replaces_app(context: Context, app_id: int = 0) -> bool:
    """Whether the computer has something saved for an App other than this one."""
    saved = context.saved()
    any_saved = bool(saved.get(KEY_FILE) or saved.get(APP_ID))
    return any_saved and saved.get(APP_ID, "").strip() != str(app_id)


def usable_key(context: Context, key: str) -> bool:
    """Whether a path is a key file outside the project."""
    if not key or "-----" in key:
        return False
    path = Path(key)
    try:
        inside = path.resolve().is_relative_to(context.root.resolve())
        return not inside and "PRIVATE KEY" in path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False


def named_app(context: Context) -> tuple[int, str, str]:
    """The App ID and name in the repository's variables, or why they cannot be read."""
    found: list[str] = []
    for name in (APP_ID_VARIABLE, SLUG_VARIABLE):
        result = context.gh.api("GET", f"repos/{context.repository}/actions/variables/{name}")
        if not result.ok and result.status != NOT_FOUND:
            return 0, "", reason(result)
        data = cast(dict[str, Any], result.data) if result.ok else {}
        found.append(str(data.get("value", "")).strip())
    return (int(found[0]) if found[0].isdigit() else 0), found[1], ""


def variable_changes(context: Context, app_id: int, slug: str) -> list[Change]:
    """The changes the repository's two variables still need."""
    changes = [
        variable_change(context.gh, context.repository, APP_ID_VARIABLE, str(app_id)),
        variable_change(context.gh, context.repository, SLUG_VARIABLE, slug),
    ]
    return [change for change in changes if not change.done]


def record_app(
    context: Context, values: Mapping[str, str], changes: list[Change], slug: str
) -> None:
    """Set the repository's variables and the computer's values. Each one is tried, so a later
    run can find the App, and every one that failed is named."""
    problems: list[str] = []
    for change in changes:
        refused = apply(context.gh, change)
        if refused:
            problems.append(f"GitHub refused {change.name}: {refused}")
    for name, value in values.items():
        try:
            context.computer.set_variable(name, value)
        except OSError as error:
            problems.append(f"Could not save {name} = {value}: {error}. Set it yourself.")
    if problems:
        raise StepFailed("\n".join([f"The agent App {slug} and its key are kept, but:", *problems]))
