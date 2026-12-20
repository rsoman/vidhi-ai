"""The environment of one team run, shared by the headless steps and the interview in the terminal.

Why a module of its own: both ways of starting Claude Code for a step must lock it down in exactly
the same way, so the rule lives in one place and neither can drift from the other.
"""

import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from vidhi.adapters.claude_cli import minimal_env, step_model_env
from vidhi.core.project import Project


@contextmanager
def team_env(
    source: dict[str, str], project: Project, *, role: str, model: str
) -> Generator[dict[str, str]]:
    """Yield the whole environment for a run as role on model; its folders go when the run ends.

    source is the owner's environment with the agent App's token already added
    (config.wiring.with_agent_token).

    How:
    1. make two empty folders, removed afterwards: the GitHub CLI's config, so the agent cannot use
       a stored sign-in, and the run's own home (see minimal_env);
    2. build the minimal environment for the role, keeping only the owner-login variable the
       project names;
    3. put the step's model on every subagent the run starts (step_model_env).
    """
    with tempfile.TemporaryDirectory(prefix="vidhi-run-") as scratch:
        gh_config, home = Path(scratch) / "gh", Path(scratch) / "home"
        gh_config.mkdir()
        home.mkdir()
        env = minimal_env(
            source, role=role, gh_config=gh_config, keep=(project.owner_variable,), home=home
        )
        env.update(step_model_env(model))
        yield env
