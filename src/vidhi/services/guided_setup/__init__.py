"""The guided setup: its steps in order."""

from collections.abc import Iterator

from vidhi.core.guided_setup import Step
from vidhi.core.project import ProjectConfigError, load_project
from vidhi.core.starting_point import Start, starting_point
from vidhi.services.guided_setup.app_steps import app_steps
from vidhi.services.guided_setup.computer_steps import computer_steps
from vidhi.services.guided_setup.context import Context
from vidhi.services.guided_setup.git_step import GitStep
from vidhi.services.guided_setup.github_steps import github_steps
from vidhi.services.guided_setup.left_steps import LeftSteps
from vidhi.services.guided_setup.new_files_step import NewFilesStep
from vidhi.services.guided_setup.plan_step import PlanStep
from vidhi.services.guided_setup.publish_step import PublishStep
from vidhi.services.guided_setup.pull_request import PullRequestStep
from vidhi.services.setup_files import other_remote_url, remote_url

__all__ = ["Context", "project_problem", "setup_steps"]


def setup_steps(context: Context) -> Iterator[Step]:
    """Every step, in the order setup deals with them. Later steps are made only when reached,
    because they read what earlier steps set up."""
    yield from computer_steps(context)
    if _holds_nothing(context):
        yield NewFilesStep(context)
    elif not (context.root / ".git").exists():
        yield GitStep(context)
    yield PublishStep(context)
    yield from app_steps(context)
    yield PlanStep(context)
    yield PullRequestStep(context)
    yield from github_steps(context)
    yield from LeftSteps(context).steps()


def project_problem(context: Context) -> str:
    """Why setup may not start on this project at all, or ""."""
    if _starting_point(context) is Start.OTHER_HOST:
        address = remote_url(context.root) or other_remote_url(context.root)
        return f"Only GitHub is supported. This project's remote is {address}."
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


def _starting_point(context: Context) -> Start:
    """Where this project is."""
    root = context.root
    commits = (root / ".git").exists() and bool(context.head())
    remote = remote_url(root) or other_remote_url(root)
    return starting_point(remote, empty=_holds_nothing(context), commits=commits)


def _holds_nothing(context: Context) -> bool:
    """Whether the folder has no files and no commits; a bare `git init` still counts."""
    root = context.root
    if any(path.name != ".git" for path in root.iterdir()):
        return False
    return not ((root / ".git").exists() and context.head())
