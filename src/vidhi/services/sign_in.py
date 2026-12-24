"""Finds the Claude sign-in for a run, looking at this computer's saved one when needed."""

import logging
import tempfile
from collections.abc import Mapping
from pathlib import Path

from vidhi.adapters.claude_cli import minimal_env, saved_sign_in
from vidhi.core.claude_sign_in import (
    BOTH,
    KEY_VARIABLE,
    NOTHING_GIVEN,
    SUBSCRIPTION_VARIABLE,
    SignIn,
    choose,
)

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


def key_conflict(environ: Mapping[str, str], *, installed: bool) -> str:
    """Why an API key set here cannot be used, or "" when it can or there is none. The saved
    sign-in is looked at only on a person's computer with Claude Code installed.
    """
    if not environ.get(KEY_VARIABLE, "").strip():
        return ""
    if environ.get(SUBSCRIPTION_VARIABLE, "").strip():
        return BOTH
    automated = environ.get("GITHUB_ACTIONS") == "true" or environ.get("CI") == "true"
    if automated or not installed:
        return ""
    return run_sign_in(environ).problem


def say_billing(signed: SignIn) -> None:
    """Say that the run is billed to the owner's API key, when it is."""
    if signed.kind and signed.kind.billed:
        # Said now, not with the result, so it is seen before any money is spent.
        log.warning(signed.kind.billed)
