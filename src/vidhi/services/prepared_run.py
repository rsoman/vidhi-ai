"""The one way a Claude run is prepared: what is billed, the locked-down settings, and the check
that the harness's rules and guard will load.
"""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from vidhi.core.claude_sign_in import SignIn
from vidhi.core.issue_account import BY_COMMAND_VARIABLE
from vidhi.core.project import Project
from vidhi.core.steps import STEP_ROLES
from vidhi.services import guard_sign, plugin_check
from vidhi.services.claude_run import Box
from vidhi.services.sign_in import say_billing
from vidhi.services.team_box import BoxError
from vidhi.services.team_env import team_env


@dataclass(frozen=True)
class PreparedRun:
    """What a flow needs to start Claude: the run's settings, or why it must not start."""

    env: dict[str, str]
    problem: str = ""
    # What the run record says when the plugin was not the reason.
    note: str = ""

    def guard_called(self) -> bool:
        """Whether the guard was called in this run. Ask before the run is closed."""
        return guard_sign.was_called(self.env)


@contextmanager
def prepared_run(  # noqa: PLR0913 (each names one thing about the run, at both calls)
    project: Project,
    source: dict[str, str],
    *,
    step: str,
    model: str,
    plugin_dir: Path | None,
    signed: SignIn,
    box: Box | None = None,
) -> Generator[PreparedRun]:
    """Prepare a team run of a step and remove its temporary folders afterwards. The team never
    works without its rules and guard, so a problem means Claude is not started.
    """
    say_billing(signed)
    with team_env(source, project, role=STEP_ROLES[step], model=model, sign_in=signed) as env:
        if step == "onboard":
            env[BY_COMMAND_VARIABLE] = "1"
        start = box.check if box else None
        try:
            problem = plugin_check.plugin_problem(
                step, model=model, plugin_dir=plugin_dir, env=env, start=start
            )
        except BoxError as error:
            note = "The team's commands could not be run in a container."
            yield PreparedRun(env, str(error), note)
            return
        yield PreparedRun(env, problem or "")
