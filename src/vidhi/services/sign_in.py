"""Finds the Claude sign-in for a run, looking at this computer's saved one when needed."""

import logging
import tempfile
from collections.abc import Mapping
from pathlib import Path

from vidhi.adapters.claude_cli import minimal_env, saved_sign_in
from vidhi.core.claude_sign_in import NOTHING_GIVEN, SignIn, choose

log = logging.getLogger(__name__)


def _saved(environ: Mapping[str, str]) -> str:
    """How Claude Code is signed in, seen the way a team run sees it, without token or key."""
    with tempfile.TemporaryDirectory(prefix="vidhi-sign-in-") as scratch:
        home = Path(scratch)
        env = minimal_env(
            dict(environ), role="engineer", gh_config=home, home=home, sign_in=NOTHING_GIVEN
        )
        return saved_sign_in(env)


# Asks Claude Code. Tests replace it, so they never start the real program.
SAVED = _saved


def run_sign_in(environ: Mapping[str, str]) -> SignIn:
    """The sign-in a run started with these settings would use."""
    return choose(environ, saved=lambda: SAVED(environ))


def say_billing(signed: SignIn) -> None:
    """Say that the run is billed to the owner's API key, when it is."""
    if signed.kind and signed.kind.billed:
        # Said now, not with the result, so it is seen before any money is spent.
        log.warning(signed.kind.billed)
