"""Separates the plain text blocks in a shell command (heredocs) from the command itself, so the
guard does not read the text as commands.
"""

import re

# The word that stands where a heredoc was, so the guard knows text is fed to that command.
HEREDOC = "<<heredoc"
NO_END = "A heredoc in this command has no end marker line; blocked to be safe."

# `<<EOF`, `<<'EOF'`, `<<"EOF"` and `<<-EOF`, but not the here-string `<<<`.
START = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|([A-Za-z0-9_.-]+))")


def split_heredocs(command: str) -> tuple[str, str] | None:
    """Split a command into its command lines and its text blocks. None when a block is never
    closed.
    """
    lines = command.split("\n")
    kept: list[str] = []
    texts: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        kept.append(START.sub(f" {HEREDOC} ", line))
        for dash, single, double, bare in START.findall(line):
            end = single or double or bare
            start = index
            while index < len(lines) and not _is_end(lines[index], end, dash == "-"):
                index += 1
            if index == len(lines):
                return None
            texts.extend(lines[start:index])
            index += 1  # past the end marker line
    return "\n".join(kept), "\n".join(texts)


def _is_end(line: str, end: str, tabs_allowed: bool) -> bool:
    """Whether a line closes the heredoc. With `<<-`, leading tabs are ignored."""
    return (line.lstrip("\t") if tabs_allowed else line) == end
