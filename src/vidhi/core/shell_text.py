"""Reads a shell command the way the shell does, so the guard can tell commands from text that is
only passed on, such as the words of a comment.
"""

import re
import shlex
from dataclasses import dataclass, field

from vidhi.core.shell_words import HEREDOC, HIDDEN, HIDE, SEPARATOR, is_harness_command

NO_END = "A heredoc in this command has no end marker line; blocked to be safe."
UNCLEAR = (
    "The guard cannot follow the quotes in this command, so it cannot tell where its heredoc ends; "
    "blocked to be safe. Write it plainly, with the marker as <<'EOF'."
)
# `<<EOF`, `<<'EOF'`, `<<"EOF"` and `<<-EOF`, followed by the end of the word.
START = re.compile(
    r"<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n\\$`]+)\"|([A-Za-z0-9_.-]+))(?=[\s;&|<>)]|$)"
)
# A variable with more than its name, such as ${x:-"y"}, can hold quotes of its own.
VARIABLE = r"\$\{(?!\w+\})"
# Shell forms that change what the quotes, signs or program names after them mean: $'...', a
# function, and sums in (( )).
TRICKY = re.compile(rf"\$'|{VARIABLE}|\(\s*[()]|function\s")
DOUBLE_QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"', re.DOTALL)
# `<(...)` and `>(...)`: the command inside runs, and its output is fed to the one outside.
PROCESS = re.compile(r"[<>](?=\()")
FED_BY_PROCESS = f" {HEREDOC} \n"
# Where a redirect starts.
REDIRECT_SIGN = re.compile(r"&>|[<>]")
# What may stand right in front of a redirect sign without ending a word there.
JOINED = re.compile(r"(?:^|[\s;&|()<>])\d*$|[<>&]$")
# Programs that only pass on the text they are given.
PASS_ON = {"gh", "echo", "printf", "cat"}
GIT_PASS_ON = {"commit", "tag"}


class UnreadableCommand(ValueError):
    """The end of a heredoc cannot be found. The message says why."""


@dataclass(frozen=True)
class Reading:
    """A command without its heredoc texts, and those texts. Special characters in text that is only
    passed on are hidden. live_text is what the shell, or a program it starts, may run."""

    commands: str
    text: str = ""
    live_text: str = ""


@dataclass
class _Piece:
    """One command of a line, cut into its code and the text in its quotes and heredocs."""

    parts: list[tuple[str, bool]] = field(default_factory=list[tuple[str, bool]])
    texts: list[tuple[str, bool]] = field(default_factory=list[tuple[str, bool]])
    separator: str = ""

    def written(self) -> str:
        """The command as it was typed, without heredoc texts."""
        return "".join(text for text, _quoted in self.parts)


@dataclass(frozen=True)
class _Heredoc:
    """A heredoc whose text comes on the next lines, and the command it belongs to."""

    owner: _Piece
    end: str
    tabs: bool
    quoted: bool


def read_command(command: str) -> Reading:
    """Split a command into its command lines and its heredoc texts."""
    pieces = None if any(char in HIDDEN for char in command) else _Reader(command).pieces()
    if pieces is None:
        if re.search(r"(?<!<)<<(?!<)", command):
            raise UnreadableCommand(UNCLEAR)
        return Reading(PROCESS.sub(FED_BY_PROCESS, command))
    commands: list[str] = []
    texts: list[str] = []
    live: list[str] = []
    for piece in pieces:
        safe = _passes_on(piece.written())
        commands += [
            text.translate(HIDE) if quoted and safe else text for text, quoted in piece.parts
        ]
        commands.append(piece.separator)
        texts += [text for text, _quoted in piece.texts]
        live += [text for text, quoted in piece.texts if not (quoted and safe)]
    return Reading("".join(commands), "\n".join(texts), "\n".join(live))


def _passes_on(written: str) -> bool:
    """Whether a command's program only passes on the text it is given."""
    try:
        words = shlex.split(written)
    except ValueError:
        return False
    if not words:
        return False
    if words[0] == "git":
        return len(words) > 1 and words[1] in GIT_PASS_ON
    return words[0] in PASS_ON or is_harness_command(words)


class _Reader:
    """Goes through a command one character at a time, keeping track of the quotes."""

    def __init__(self, command: str) -> None:
        """Start at the beginning, with one empty command."""
        self.command = command
        self.at = 0
        self.found = [_Piece()]
        self.waiting: list[_Heredoc] = []

    def pieces(self) -> list[_Piece] | None:
        """The commands in order, or None when a quote cannot be followed."""
        while self.at < len(self.command):
            if not self._read_next():
                return None
        if self.waiting:
            raise UnreadableCommand(NO_END)
        return self.found

    def _read_next(self) -> bool:
        """Read one quote, comment, heredoc sign, separator or plain character. False when it cannot
        be followed."""
        char = self.command[self.at]
        if TRICKY.match(self.command, self.at):
            return False
        if self.command.startswith("\\\n", self.at):
            self.at += 2  # the line runs on into the next
            return True
        if char == "\\":
            self._take(2)
            return True
        if char == "'":
            return self._single_quotes()
        if char == '"':
            return self._double_quotes()
        if char == "#" and self._starts_a_word():
            return self._comment()
        if REDIRECT_SIGN.match(self.command, self.at):
            return self._redirect()
        separator = SEPARATOR.match(self.command, self.at)
        if separator:
            return self._next_command(separator.group(0))
        self._take(1)
        return True

    def _take(self, length: int, *, quoted: bool = False) -> None:
        """Add the next characters to the current command."""
        self.found[-1].parts.append((self.command[self.at : self.at + length], quoted))
        self.at += length

    def _starts_a_word(self) -> bool:
        """Whether the place before this one ends a word."""
        return self.at == 0 or self.command[self.at - 1] in " \t\n;&|()<>"

    def _single_quotes(self) -> bool:
        """Read up to the closing quote; nothing inside means anything to the shell."""
        end = self.command.find("'", self.at + 1)
        if end < 0:
            return False
        self._take(end + 1 - self.at, quoted=True)
        return True

    def _double_quotes(self) -> bool:
        """Read up to the closing quote, passing over escaped ones."""
        found = DOUBLE_QUOTED.match(self.command, self.at)
        if not found or re.search(VARIABLE, found.group(0)):
            return False
        self._take(len(found.group(0)))
        return True

    def _comment(self) -> bool:
        """Read to the end of the line. A quote in a comment is not followed."""
        end = self.command.find("\n", self.at)
        length = (len(self.command) if end < 0 else end) - self.at
        if re.search(r"['\"]", self.command[self.at : self.at + length]):
            return False
        self._take(length)
        return True

    def _redirect(self) -> bool:
        """Read a redirect sign as the start of a word, a command in `<(...)`, or a heredoc sign."""
        if not JOINED.search(self.command[max(0, self.at - 12) : self.at]):
            self.found[-1].parts.append((" ", False))
        if PROCESS.match(self.command, self.at):
            self.found[-1].separator = FED_BY_PROCESS
            self.found.append(_Piece())
            self.at += 1
            return True
        if not self.command.startswith("<<", self.at):
            self._take(1)
            return True
        if self.command.startswith("<<<", self.at):
            self._take(3)
            return True
        sign = START.match(self.command, self.at)
        if not sign:
            return False
        dash, single, double, bare = sign.groups()
        owner = self.found[-1]
        end = single or double or bare
        self.waiting.append(_Heredoc(owner, end, dash == "-", quoted=bare is None))
        owner.parts.append((f" {HEREDOC} ", False))
        self.at = sign.end()
        return True

    def _next_command(self, separator: str) -> bool:
        """End the current command. After a line break come the texts of the line's heredocs."""
        self.found[-1].separator = separator
        self.found.append(_Piece())
        self.at += len(separator)
        if separator != "\n":
            return True
        waiting, self.waiting = self.waiting, []
        return all(self._heredoc_text(heredoc) for heredoc in waiting)

    def _heredoc_text(self, heredoc: _Heredoc) -> bool:
        """Read lines up to the heredoc's end line. Without quotes around the marker, a line that
        ends in a backslash runs on into the next, so the end line cannot be told for sure."""
        kept: list[str] = []
        while self.at < len(self.command):
            end = self.command.find("\n", self.at)
            end = len(self.command) if end < 0 else end
            line = self.command[self.at : end]
            self.at = end + 1
            if (line.lstrip("\t") if heredoc.tabs else line) == heredoc.end:
                heredoc.owner.texts.append(("\n".join(kept), heredoc.quoted))
                return True
            if line.endswith("\\") and not heredoc.quoted:
                return False
            kept.append(line)
        raise UnreadableCommand(NO_END)
