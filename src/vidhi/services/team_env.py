"""The settings of a team run, shared by every way of starting one so they are locked down the same
way.
"""

import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from vidhi.adapters.claude_cli import minimal_env, step_model_env
from vidhi.core.claude_sign_in import SignIn
from vidhi.core.constants import GUARD_SIGN_VARIABLE, ISOLATE_VARIABLE
from vidhi.core.project import Project

COMMAND_LIMIT_MS = 30 * 60 * 1000


@contextmanager
def team_env(
    source: dict[str, str], project: Project, *, role: str, model: str, sign_in: SignIn
) -> Generator[dict[str, str]]:
    """Give the settings for a run as a role, with temporary empty folders that are removed
    afterwards.
    """
    with tempfile.TemporaryDirectory(prefix="vidhi-run-") as scratch:
        gh_config, home = Path(scratch) / "gh", Path(scratch) / "home"
        gh_config.mkdir()
        home.mkdir()
        env = minimal_env(
            source,
            role=role,
            gh_config=gh_config,
            keep=(project.owner_variable,),
            home=home,
            sign_in=sign_in,
        )
        env.update(step_model_env(model))
        env[GUARD_SIGN_VARIABLE] = str(Path(scratch) / "guard-was-called")
        # A full check of the tests takes longer than Claude Code's usual limit for a command.
        env["BASH_DEFAULT_TIMEOUT_MS"] = env["BASH_MAX_TIMEOUT_MS"] = str(COMMAND_LIMIT_MS)
        if source.get("GITHUB_ACTIONS") == "true":
            env[ISOLATE_VARIABLE] = "1"
            if "GITHUB_REPOSITORY" in source:
                env["GITHUB_REPOSITORY"] = source["GITHUB_REPOSITORY"]
        yield env
