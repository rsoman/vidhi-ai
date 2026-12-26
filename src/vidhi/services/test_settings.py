"""Which settings the tests run by, and whether a team step can run them at all. Where tests run in
containers, the settings come from the default branch, so a pull request cannot change how its own
tests run."""

from dataclasses import replace

import httpx

from vidhi.adapters import docker
from vidhi.config.env import environment
from vidhi.config.wiring import MissingTokenError, client_for, uses_containers
from vidhi.core.github import GitHubError
from vidhi.core.project import (
    SETTINGS_FILE,
    Project,
    ProjectConfigError,
    parse_project,
)
from vidhi.core.steps import TEST_STEPS
from vidhi.core.test_runs import NO_CONTAINERS, NO_DIGEST, NO_GIT, NO_IMAGE, NOT_FETCHED
from vidhi.services import test_services

UNREADABLE = "The project settings of the default branch could not be read, so no test was run: {}"


class SettingsForTestsError(Exception):
    """The settings the tests must run by cannot be had."""


def settings_for_tests(project: Project) -> Project:
    """The settings the tests run by: the default branch's where containers are used, else the
    ones given."""
    if not uses_containers():
        return project
    # The repository GitHub names, not the one the branch's own settings name.
    repository = environment().get("GITHUB_REPOSITORY") or project.repository
    try:
        client = client_for(replace(project, repository=repository))
        address = f"/repos/{repository}/contents/{SETTINGS_FILE.as_posix()}"
        text = client.get_text(address)
        if text is None:
            raise SettingsForTestsError(UNREADABLE.format("it has none."))
        return parse_project(text, project.root)
    except (MissingTokenError, GitHubError, ProjectConfigError, httpx.HTTPError) as error:
        raise SettingsForTestsError(UNREADABLE.format(error)) from error


def setup_problem(step: str, project: Project) -> str | None:
    """Why a team step that can run tests must not start, or None. It is asked before Claude
    starts, so a setup problem costs no Claude time."""
    if step not in TEST_STEPS or not uses_containers():
        return None
    try:
        settings = settings_for_tests(project)
    except SettingsForTestsError as error:
        return str(error)
    images = [runner.image or settings.test_image for runner in settings.runners]
    services = tuple(service for runner in settings.runners for service in runner.services)
    return _image_problem(images) or test_services.image_problem(services) or None


def _image_problem(images: list[str]) -> str | None:
    """The first thing wrong with the images the tests would run in, or None."""
    if not images:
        return None
    for image in images:
        if not image:
            return NO_IMAGE
        if "@sha256:" not in image:
            return NO_DIGEST.format(image=image)
    if not docker.available():
        return NO_CONTAINERS
    for image in dict.fromkeys(images):
        shown = image.split("@")[0]
        if not docker.fetch(image):
            return NOT_FETCHED.format(image=shown)
        if not docker.has_git(image):
            return NO_GIT.format(image=shown)
    return None
