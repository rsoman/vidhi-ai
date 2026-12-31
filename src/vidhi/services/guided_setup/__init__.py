"""The guided setup: its steps in order."""

from collections.abc import Iterator

from vidhi.core.guided_setup import Step
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.services.guided_setup.app_steps import app_steps
from vidhi.services.guided_setup.computer_steps import computer_steps
from vidhi.services.guided_setup.context import Context
from vidhi.services.guided_setup.github_steps import github_steps
from vidhi.services.guided_setup.image_step import ImageStep
from vidhi.services.guided_setup.left_steps import LeftSteps
from vidhi.services.guided_setup.project_steps import FilesStep
from vidhi.services.guided_setup.pull_request import PullRequestStep
from vidhi.services.guided_setup.repository_step import RepositoryStep

__all__ = ["Context", "setup_steps", "version_problem"]


def setup_steps(context: Context) -> Iterator[Step]:
    """Every step, in the order setup deals with them. Later steps are made only when reached,
    because they read what earlier steps set up."""
    yield from computer_steps(context)
    yield RepositoryStep(context)
    yield from app_steps(context)
    yield FilesStep(context)
    yield ImageStep(context)
    yield from github_steps(context)
    yield from LeftSteps(context).steps()
    yield PullRequestStep(context)


def version_problem(context: Context) -> str:
    """Why setup may not go on in a project that names another harness version, or ""."""
    try:
        version = load_project(context.root).vidhi_version
    except ProjectConfigError:
        return ""
    if not version or version == context.version:
        return ""
    return (
        f"This project uses vidhi {version}, and this is vidhi {context.version}. Run "
        "`harness-move` to move it, then run `vidhi init` again."
    )
