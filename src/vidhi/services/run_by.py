"""Who ran a step: the login written in its run record."""

from collections.abc import Mapping
from typing import Protocol

from vidhi.core.github import GitHubError

# Written when no person can be named.
UNKNOWN = "unknown"
AUTOMATIC = "automatic"


class SignedIn(Protocol):
    """A GitHub client that can say who its token belongs to."""

    def viewer_login(self) -> str:
        """The login the token signs in as."""
        ...


def ran_by_from_sign_in(github: SignedIn) -> str:
    """The owner's login from their GitHub sign-in, or "unknown"."""
    try:
        return github.viewer_login() or UNKNOWN
    except GitHubError:
        return UNKNOWN


def ran_by_from_environment(environ: Mapping[str, str]) -> str:
    """Who started the workflow run, or "automatic" when no person did."""
    actor = environ.get("GITHUB_TRIGGERING_ACTOR") or environ.get("GITHUB_ACTOR", "")
    if not actor or actor.endswith("[bot]") or environ.get("GITHUB_EVENT_NAME") == "schedule":
        return AUTOMATIC
    return actor
