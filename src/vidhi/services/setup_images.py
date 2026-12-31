"""Names the test images, install commands and package sites of a project's settings. It asks
through the Questions it is given: harness-init passes the owner, the guided setup fixed answers."""

import io
import json
import shlex
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Protocol, TextIO

from vidhi.adapters import registry
from vidhi.core.images import NO_DIGEST_FOUND, parse_image, suggested_image
from vidhi.core.package_sites import missing_sites
from vidhi.core.project import (
    IMAGE_NAME,
    SETTINGS_FILE,
    Project,
    ProjectConfigError,
    load_project,
)
from vidhi.core.toml_text import Setting
from vidhi.services.images import IMAGE_NOTE, LookUp, another_image, write_setting
from vidhi.services.setup_files import SetupError, has_node_project

NONE = "none"


class Questions(Protocol):
    """How setup asks the owner."""

    out: TextIO
    no_input: bool

    def text(self, label: str, flag: str, given: str | None, default: str | None) -> str:
        """One answer in words."""
        ...

    def confirm(self, prompt: str, yes: bool) -> bool:
        """A yes or no."""
        ...


def check_image_answers(root: Path, image: str | None, installs: list[str]) -> None:
    """Stop, before anything is written, when an answer given up front cannot be used."""
    if image is not None and image.lower() != NONE and not IMAGE_NAME.fullmatch(image):
        raise SetupError(f"--image '{image}' is not an image name.")
    try:
        runners = load_project(root).runners
        prefixes = {key for runner in runners for key in (runner.prefix, runner.name) if key}
    except ProjectConfigError:
        prefixes = set[str]()
    for item in installs:
        prefix, equals, command = item.partition("=")
        if not equals:
            raise SetupError(f"--install '{item}' is not prefix=command.")
        if prefix not in prefixes:
            raise SetupError(
                f"--install names '{prefix}', but the settings have no such kind of test."
            )
        try:
            shlex.split(command)
        except ValueError as error:
            raise SetupError(f"--install '{item}' could not be read: {error}.") from error


class ImageSetup:
    """Fills in the images, install commands and allowed websites of a project's settings."""

    def __init__(self, asker: Questions, root: Path, look_up: LookUp | None, *, yes: bool):
        """Hold what the questions need."""
        self._asker, self._root, self._yes = asker, root, yes
        self._look_up = look_up or registry.look_up

    def run(self, image: str | None, installs: list[str]) -> None:
        """Ask for what is missing or old and write it. Settings that cannot be read are left to
        the health check to report."""
        try:
            project = load_project(self._root)
        except ProjectConfigError:
            return
        if not project.test_image:
            self._separate_images(project)
            project = load_project(self._root)
        self._default_image(project, image)
        for number, runner in enumerate(project.runners):
            if runner.image:
                self._update(runner.image, Setting("runners", "image", "", number))
        services = [service for runner in project.runners for service in runner.services]
        for number, service in enumerate(services):
            self._update(service.image, Setting("runners.services", "image", "", number))
        self._install_commands(project, installs)
        languages = project.stack
        if has_node_project(self._root):
            languages += ("node",)
        self._package_sites(project, languages)
        both = "python" in languages and bool({"node", "typescript-react"} & set(languages))
        if both or another_image(load_project(self._root)):
            self._asker.out.write(IMAGE_NOTE + "\n")

    def _package_sites(self, project: Project, languages: tuple[str, ...]) -> None:
        """Offer to allow the package sites of the project's languages that are not listed."""
        missing = missing_sites(languages, project.allowed_sites)
        if not missing:
            return
        question = f"Allow the team's commands to reach {', '.join(missing)}"
        if not self._asker.confirm(question, self._yes):
            return
        listed = [*project.allowed_sites, *missing]
        try:
            write_setting(self._root, Setting("network", "allowed", listed))
        except ValueError:
            # Such as a list written over several lines, which is not rewritten.
            self._asker.out.write(
                f"Add these to [network] allowed in {SETTINGS_FILE.as_posix()} by hand: "
                f"{', '.join(missing)}\n"
            )
            return
        self._asker.out.write(f"Set allowed in {SETTINGS_FILE.as_posix()}.\n")

    def _separate_images(self, project: Project) -> None:
        """Give a kind of test its own image when the first kind's image cannot run it."""
        without = [(n, runner) for n, runner in enumerate(project.runners) if not runner.image]
        first = suggested_image((), (without[0][1],)) if without else ""
        for number, runner in without:
            suggestion = suggested_image((), (runner,))
            if suggestion == first:
                continue
            label = f"Test image for {runner.label} (an official image, or none)"
            name = self._asker.text(label, "--image", None, suggestion)
            pinned = "" if name.lower() == NONE else name if "@" in name else self._pinned(name)
            if pinned:
                self._write(Setting("runners", "image", pinned, number))

    def _default_image(self, project: Project, given: str | None) -> None:
        """The image for every kind of test that names none of its own."""
        current = project.test_image
        if current and (given is None or given == parse_image(current).shown):
            self._update(current, Setting("tests", "image", ""))
            return
        # Only the kinds of test with no image of their own run in this one.
        sharing = tuple(runner for runner in project.runners if not runner.image)
        suggestion = suggested_image(project.stack, sharing)
        label = "Test image (an official Python, Node or browser image, or none)"
        name = self._asker.text(label, "--image", given, suggestion)
        if name.lower() == NONE:
            return
        if current and not self._asker.confirm(
            f"Replace {parse_image(current).shown} by {name}", self._yes
        ):
            return
        pinned = name if "@" in name else self._pinned(name)
        if pinned:
            self._write(Setting("tests", "image", pinned))

    def _update(self, current: str, place: Setting) -> None:
        """Offer a digest to an image without one, and the newer build to one with an old one."""
        image = parse_image(current)
        pinned = self._pinned(image.shown, quiet=bool(image.digest))
        if not pinned or pinned == current:
            return
        what = "has a newer build. Write its digest" if image.digest else "has no digest. Write it"
        if self._asker.confirm(f"{image.shown} {what}", self._yes):
            self._write(replace(place, value=pinned))

    def _pinned(self, name: str, *, quiet: bool = False) -> str:
        """The name with today's digest, or "" when it cannot be looked up."""
        try:
            return f"{name}@{self._look_up(parse_image(name)).digest}"
        except registry.RegistryError:
            if not quiet:
                self._asker.out.write(NO_DIGEST_FOUND.format(name=name) + "\n")
            return ""

    def _install_commands(self, project: Project, given: list[str]) -> None:
        """Ask once for the install command of each kind of test that says nothing about it."""
        answers = dict(item.split("=", 1) for item in given if "=" in item)
        text = (self._root / SETTINGS_FILE).read_text(encoding="utf-8")
        written = tomllib.loads(text).get("runners", [])
        for number, runner in enumerate(project.runners):
            key = runner.name if runner.name in answers else runner.prefix
            given_here = key in answers
            # A file that says nothing stays so when no one can be asked.
            if not given_here and ("install" in written[number] or self._asker.no_input):
                continue
            shared = [other.prefix for other in project.runners].count(runner.prefix) > 1
            what = f"{runner.name} in {runner.prefix}" if shared and runner.name else runner.prefix
            label = f"Install command for {what} (none if the image holds what it needs)"
            answer = self._asker.text(label, "--install", answers.get(key), NONE)
            try:
                words = [] if answer.lower() == NONE else shlex.split(answer)
            except ValueError as error:
                self._asker.out.write(
                    f"That command could not be read ({error}), so it is left out.\n"
                )
                continue
            self._write(Setting("runners", "install", words, number))

    def _write(self, setting: Setting) -> None:
        """Write one setting, or say what to set by hand when the file cannot take it."""
        try:
            write_setting(self._root, setting)
        except ValueError as error:
            table = f"[{setting.table}]"
            if setting.table == "runners.services":
                table = f"[[runners.services]] number {setting.number + 1}"
            if setting.table == "runners":
                table = f"[[runners]] number {setting.number + 1}"
            line = f"{setting.key} = {json.dumps(setting.value)} under {table}"
            self._asker.out.write(
                f"Set it by hand in {SETTINGS_FILE.as_posix()}: {line} ({error})\n"
            )
            return
        self._asker.out.write(f"Set {setting.key} in {SETTINGS_FILE.as_posix()}.\n")


@dataclass
class _Chosen:
    """Answers with the image already chosen and every suggestion, so nothing waits."""

    out: TextIO
    no_input: bool = True

    def text(self, label: str, flag: str, given: str | None, default: str | None) -> str:
        """The chosen image for the image question, else the suggestion."""
        return given or default or NONE

    def confirm(self, prompt: str, yes: bool) -> bool:
        """Yes: all of it is shown to the owner before anything is written."""
        return True


def name_images(root: Path, image: str) -> str:
    """Write the test images, install commands and package sites, and return what was said."""
    said = io.StringIO()
    ImageSetup(_Chosen(said), root, None, yes=True).run(image, [])
    return said.getvalue()
