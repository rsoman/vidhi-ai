"""Finds out whether the guard was called in a team run. Without the guard, nothing checks what the
team does, so such a run is not finished."""

from collections.abc import Mapping
from pathlib import Path

from vidhi.core.constants import GUARD_SIGN_VARIABLE

NOT_STARTED = (
    "The harness's guard did not start, so the team worked without it or not at all. Nothing this "
    "run left counts as finished. The likely cause is that the harness's plugin could not install "
    "its guard: check that `uv` is installed and that the network is reachable, then run the step "
    "again."
)


def was_called(env: Mapping[str, str]) -> bool:
    """Whether the guard left its sign in the run that had these settings."""
    return Path(env[GUARD_SIGN_VARIABLE]).is_file()
