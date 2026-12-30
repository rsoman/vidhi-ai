"""The one way a message to the owner is written on an issue or PR."""

from vidhi.core.github import GitHub
from vidhi.core.team_message import starts_with_state


def post_team(github: GitHub, place: int, message: str) -> int:
    """Write a team message and return its comment id. The message must start with one of the
    three states, so that none is posted without saying whose turn it is."""
    if not starts_with_state(message):
        raise ValueError("A team message starts with a state line.")
    return github.create_comment(place, message)
