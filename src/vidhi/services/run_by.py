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
    """The owner's login from their own GitHub sign-in, or "unknown" when it cannot be read.

    The sign-in is the one thing a team run cannot fake, so it is used and not a name from a file.
    """
    try:
        return github.viewer_login() or UNKNOWN
    except GitHubError:
        return UNKNOWN


def ran_by_from_environment(environ: Mapping[str, str]) -> str:
    """The person who started a workflow run, or "automatic" when no person did.

    A schedule, an empty actor and a bot (such as the agent App) all count as automatic.
    """
    actor = environ.get("GITHUB_TRIGGERING_ACTOR") or environ.get("GITHUB_ACTOR", "")
    if not actor or actor.endswith("[bot]") or environ.get("GITHUB_EVENT_NAME") == "schedule":
        return AUTOMATIC
    return actor
