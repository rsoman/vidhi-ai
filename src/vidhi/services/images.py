"""The test images of a project: what setup writes for them and what the health check says."""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from vidhi.adapters import registry
from vidhi.core.images import (
    NEWER,
    NO_NEWER,
    NOT_CHECKED,
    OLD_AFTER_DAYS,
    UNSET,
    images_by_runner,
    parse_image,
)
from vidhi.core.project import SETTINGS_FILE, Project
from vidhi.core.test_runs import NO_SERVICE_DIGEST
from vidhi.core.toml_text import Setting, set_setting
from vidhi.core.version_places import USES

LookUp = Callable[..., registry.Build]


IMAGE_NOTE = (
    "Note: the team's commands run in the default image ([tests] image) only, so it must hold "
    "what every kind of test needs."
)


def another_image(project: Project) -> bool:
    """Whether a kind of test names an image other than the default one."""
    default = project.test_image
    return bool(default) and any(runner.image not in ("", default) for runner in project.runners)


def uses_harness_workflows(root: Path) -> bool:
    """Whether a workflow of the project calls the harness, so that steps can run on GitHub."""
    folder = root / ".github" / "workflows"
    workflows = [*folder.glob("*.yml"), *folder.glob("*.yaml")] if folder.is_dir() else []
    return any(USES.search(path.read_text(encoding="utf-8")) for path in workflows)


def missing_images(root: Path, project: Project) -> list[str]:
    """A problem for each kind of test with no pinned image, in a project whose tests the
    harness runs on GitHub."""
    if not uses_harness_workflows(root):
        return []
    missing = [prefix for prefix, image in images_by_runner(project) if "@sha256:" not in image]
    services = [image for image in service_images(project) if "@sha256:" not in image]
    # Two kinds of test may share a folder or a service image, which is named once.
    return [UNSET.format(prefix=prefix) for prefix in dict.fromkeys(missing)] + [
        NO_SERVICE_DIGEST.format(image=image) for image in dict.fromkeys(services)
    ]


def service_images(project: Project) -> list[str]:
    """The image of every service, in the order the settings give them."""
    return [service.image for runner in project.runners for service in runner.services]


def age_warnings(project: Project) -> list[str]:
    """What to say about each pinned image that is old, or whose age cannot be read."""
    named = (project.test_image, *(runner.image for runner in project.runners))
    named += tuple(service_images(project))
    images = dict.fromkeys(image for image in named if "@" in image)
    return [said for image in images if (said := _age_warning(image))]


def _age_warning(name: str) -> str | None:
    """The line about one image, or None when it is new enough."""
    image = parse_image(name)
    try:
        built = registry.look_up(image, digest=image.digest).created
        if built is None:
            return NOT_CHECKED.format(name=image.shown)
        days = (datetime.now(UTC) - built).days
        if days <= OLD_AFTER_DAYS:
            return None
        newest = registry.look_up(image).digest
    except registry.RegistryError:
        return NOT_CHECKED.format(name=image.shown)
    words = NO_NEWER if newest == image.digest else NEWER
    return words.format(name=image.shown, days=days)


def write_setting(root: Path, setting: Setting) -> None:
    """Set one value in the project's settings file, keeping the rest of the file."""
    path = root / SETTINGS_FILE
    text = path.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    changed = set_setting(text.replace("\r\n", "\n"), setting)
    path.write_bytes(changed.replace("\n", newline).encode("utf-8"))
