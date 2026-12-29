"""How and where Claude is started for a step."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from vidhi.adapters.claude_cli import Claude, model_refused
from vidhi.adapters.transcripts import save_transcript
from vidhi.config.env import transcripts_folder
from vidhi.core.claude_sign_in import SignIn
from vidhi.core.outcome import Outcome
from vidhi.core.project import SETTINGS_FILE, StepModel
from vidhi.services.team_box import BoxError

# The run record's transcript pointer when a run on GitHub keeps none: the repository is public, and
# GitHub lets every signed-in user download a public repository's run files.
NOT_KEPT_PUBLIC = "not-kept:public-repository"


@dataclass(frozen=True)
class RunPlace:
    """Where a step runs, for its record and log."""

    ran_on: str = "local"
    run_url: str = ""
    keep_transcript: bool = True
    ran_by: str = "unknown"


LOCAL = RunPlace()


class Box(Protocol):
    """Runs Claude so that the team's commands stay in a container."""

    # The websites and files the last run was refused.
    refused: tuple[str, ...]

    def check(self, command: list[str], env: dict[str, str]) -> str:
        """Run a command of Claude that does no work, and give what it printed."""
        ...

    def continues(self, branch: str) -> None:
        """Start the next run on this branch, when the server has it."""
        ...

    def returns(self, file: Path) -> None:
        """Let the next run write this file, which the harness waits for."""
        ...


@dataclass(frozen=True)
class ClaudeRun[C: Claude]:
    """How and where Claude is started for a step."""

    claude: C
    generic_dir: Path | None = None
    repo: Path | None = None
    plugin_dir: Path | None = None
    place: RunPlace = LOCAL
    arguments: tuple[str, ...] = ()
    # Set when the flow has already decided it, so it is not asked twice.
    sign_in: SignIn | None = None
    # Set on GitHub, where the team's commands run in a container.
    box: Box | None = None


def kept(ask: Callable[[], str], failures: list[str]) -> str:
    """What Claude printed. When the container failed, why is added to failures, and what Claude
    had printed by then is still given."""
    try:
        return ask()
    except BoxError as error:
        failures.append(str(error))
        return error.output.stdout if error.output else ""


def keep_transcript(place: RunPlace, name: str, output: str, known: tuple[str, ...]) -> str:
    """Save the run's log, if this place may keep it, and return where it is."""
    if not place.keep_transcript:
        return NOT_KEPT_PUBLIC
    pointer = save_transcript(transcripts_folder(), name, output, known=known)
    if place.ran_on == "github" and pointer.startswith("local:"):
        return "artifact:" + pointer.removeprefix("local:")
    return pointer


def explain_refused_model(outcome: Outcome, result: dict[str, Any], model: StepModel) -> None:
    """Say which setting chose the model when Claude refused it."""
    if model_refused(result):
        outcome.warn(
            f"Step '{model.step}' did not start: Claude refused the model '{model.name}' (from "
            f"{model.setting} in {SETTINGS_FILE.as_posix()}). Choose a model Claude Code knows "
            "and the subscription includes."
        )
