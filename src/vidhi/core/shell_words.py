"""Splits a shell command line into its commands, and each command into its words, from the program
it runs on.
"""

import re
import shlex
from pathlib import Path

# The word that stands where a heredoc was, so the guard knows text is fed to that command.
HEREDOC = "<<heredoc"
# Where one command ends and the next begins, except the & and | inside >&, >| and &>.
SEPARATOR = re.compile(r"&&|\|\||;|(?<![>&])\||(?<!>)&(?!>)|\n")
# A redirect in front of a command, such as `>/dev/null gh ...`. Group 1 is the file, if joined on.
REDIRECT_WORD = re.compile(r"\d*(?:&>>?|>>?[&|]?|<<<|<[&>]?)(.*)", re.DOTALL)
# Words that come before a command without being its program.
SHELL_WORDS = {"{", "!", "if", "then", "elif", "else", "do", "while", "until", "time", "coproc"}
# Characters that mean something to the shell or the guard, but nothing inside passed-on text. While
# a command is split they are swapped for characters that nobody types.
SPECIAL = "\n;&|>$`"
HIDDEN = "".join(chr(0xE000 + index) for index in range(len(SPECIAL)))
HIDE = str.maketrans(SPECIAL, HIDDEN)
SHOW = str.maketrans(HIDDEN, SPECIAL)


def show(text: str) -> str:
    """Put the hidden characters back."""
    return text.translate(SHOW)


def split_commands(text: str) -> list[tuple[str, bool]]:
    """Split a command line into its parts, and say for each whether output is piped into it."""
    parts: list[tuple[str, bool]] = []
    piped = False
    last = ""
    for index, part in enumerate(re.split(f"({SEPARATOR.pattern})", text)):
        if index % 2:
            # The |& form splits into | and an empty part, so the pipe carries over.
            piped = part == "|" or (piped and not last.strip())
        else:
            parts.append((part, piped))
            last = part
    return parts


def split_words(part: str) -> list[str]:
    """The words of one command, from its program on: without the brackets around it and the shell
    words in front of it, such as `then`. Raises ValueError when a quote is not closed."""
    words = [show(word) for word in shlex.split(part)]
    if words and part.rstrip().endswith(")"):
        words[-1] = words[-1].rstrip(")")
    moved: list[str] = []
    while words:
        words[0] = words[0].lstrip("()")
        pattern_end = next((i for i, word in enumerate(words) if word.endswith(")")), None)
        if words[0] == "case" and pattern_end is not None:
            words = words[pattern_end + 1 :]
        elif not words[0] or words[0] in SHELL_WORDS or pattern_end == 0:
            words = words[1:]
        elif length := redirect_length(words[0]):
            # Moved to the end, so the file it names is still checked.
            moved += words[:length]
            words = words[length:]
        else:
            break
    return [word for word in words + moved if word]


def redirect_length(word: str) -> int:
    """How many words the redirect that starts here takes, or 0 when the word is no redirect."""
    redirect = None if word == HEREDOC else REDIRECT_WORD.fullmatch(word)
    if redirect is None:
        return 0
    return 1 if redirect.group(1) else 2


def program_after(words: list[str], launchers: dict[str, tuple[str, ...]]) -> str | None:
    """The program a launcher runs: `uv run [--flags] <program>`, `uvx --from X <program>`."""
    name = Path(words[0]).name
    if name not in launchers:
        return name
    rest = words[1:]
    subcommand = launchers[name]
    if subcommand:
        if rest[:1] != list(subcommand):
            return None
        rest = rest[1:]
    index = 0
    while index < len(rest) and rest[index].startswith("-"):
        has_value = "=" not in rest[index] and rest[index] in {
            "--from",
            "--with",
            "--project",
            "-p",
        }
        index += 2 if has_value else 1
    return rest[index] if index < len(rest) else None


def is_harness_command(words: list[str]) -> bool:
    """Whether the program being run is one of the harness's own commands."""
    program = program_after(words, {"uv": ("run",), "uvx": ()})
    return program is not None and program.startswith("harness-")
