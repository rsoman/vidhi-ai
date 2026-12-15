"""The one table of approver commands, and the tool guard built from it.

Why: a command an approver can give must never be postable by a team role, because in an
approver's own session Claude posts under the approver's login. The guard's pattern is built from
the table, so these tests check the link holds for every command, now and when one is added.
"""

import pytest

from vidhi.core.commands import OWNER_COMMANDS, OwnerCommand
from vidhi.core.guard import OWNER_COMMAND


def _as_written(command: OwnerCommand) -> str:
    """The command as an approver would write it, with a finding id when it takes one."""
    return f"{command.word} R3" if command.takes_ids else command.word


@pytest.mark.parametrize("command", OWNER_COMMANDS, ids=lambda c: c.word)
def test_every_listed_command_is_blocked_for_roles(command: OwnerCommand) -> None:
    """Each command in the table is found by the guard, alone or inside a gh comment."""
    assert OWNER_COMMAND.search(_as_written(command))
    assert OWNER_COMMAND.search(f'gh pr comment 4 --body "{_as_written(command)}"')


def test_a_new_allow_command_is_blocked_before_it_is_listed() -> None:
    """Any /allow-... counts, so a permission added later is blocked from the start."""
    assert OWNER_COMMAND.search("/allow-anything-new")


@pytest.mark.parametrize(
    "text",
    ["src/fix/main.py", "unblock R3", "a valid point", "block the door", "./fix", "x/approve-spec"],
)
def test_paths_and_ordinary_words_are_not_commands(text: str) -> None:
    """Paths and everyday words that contain a command's letters are left alone."""
    assert OWNER_COMMAND.search(text) is None


def test_every_command_says_what_it_does() -> None:
    """Each entry explains itself, so the table reads as the list of commands for a person."""
    assert all(c.meaning.strip() for c in OWNER_COMMANDS)
    assert len({c.word for c in OWNER_COMMANDS}) == len(OWNER_COMMANDS)
