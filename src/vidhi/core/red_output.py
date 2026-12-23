"""The comment that shows how the new tests fail."""

import re

from vidhi.core.secret_scan import mask

# GitHub refuses a comment over 65,536 characters.
MOST_CHARACTERS = 50_000


def red_output(failures: list[tuple[str, str]]) -> str:
    """The text of the comment for these failing tests, each with its name and its output."""
    if not failures:
        return "No new test fails."
    share = MOST_CHARACTERS // len(failures)
    parts = ["**How the new tests fail** (the latest run, posted by the harness)"]
    parts += [_section(name, output, share) for name, output in failures]
    text = "\n\n".join(parts)
    if len(text) <= MOST_CHARACTERS * 1.1:
        return text
    return f"{text[:MOST_CHARACTERS]}\n\nThe list was cut: it is too long for a comment."


def _section(name: str, output: str, most: int) -> str:
    """One test's output as a code block, without secrets and cut when it is too long."""
    # A hidden harness line in a test's output must not be taken for a real one.
    text = mask(output).replace("<!--", "<! --").strip()
    if len(text) > most:
        text = f"{text[:most]}\n(cut: too long for a comment)"
    longest = max((len(ticks) for ticks in re.findall("`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"`{name}`\n\n{fence}text\n{text}\n{fence}"
