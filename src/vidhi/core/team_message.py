"""The three states a message to the owner starts with."""

YOUR_TURN = "Your turn."
WORKING = "The team is working. Do nothing."
DONE = "Done."


def your_turn(text: str = "") -> str:
    """A message that asks the owner to act."""
    return _with(YOUR_TURN, text)


def working(text: str = "") -> str:
    """A message that says the team goes on by itself."""
    return _with(WORKING, text)


def done(text: str = "") -> str:
    """A message that says the ticket is finished."""
    return _with(DONE, text)


def starts_with_state(text: str) -> bool:
    """Whether the first line of a message is one of the three states."""
    first = text.lstrip().splitlines()[0] if text.strip() else ""
    return first in (YOUR_TURN, WORKING, DONE)


def _with(state: str, text: str) -> str:
    """The state line, and the text under it when there is some."""
    return f"{state}\n\n{text}" if text else state


def without_state(message: str) -> str:
    """The message without its state line, when it starts with one."""
    if not starts_with_state(message):
        return message
    return message.lstrip().partition("\n")[2].lstrip("\n")


def after_state(message: str, text: str) -> str:
    """The message with one more paragraph straight under its state line."""
    state, _, rest = message.partition("\n\n")
    return f"{state}\n\n{text}\n\n{rest}" if rest else f"{state}\n\n{text}"
