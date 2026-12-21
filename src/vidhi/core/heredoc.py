"""Separates a shell command's heredoc text from its command lines, for the tool guard.

A heredoc (`cat <<'EOF'` followed by lines of text and a closing `EOF` line) hands a command
plain text. The guard must check the command lines, but must not read that text as commands,
or a report with an apostrophe in it looks like a broken command.
"""

import re

# The word that stands where a heredoc was, so the guard knows text is fed to that command.
HEREDOC = "<<heredoc"
NO_END = "A heredoc in this command has no end marker line; blocked to be safe."

# `<<EOF`, `<<'EOF'`, `<<"EOF"` and `<<-EOF`, but not the here-string `<<<`.
START = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|([A-Za-z0-9_.-]+))")


def split_heredocs(command: str) -> tuple[str, str] | None:
    """Split a command into its command lines and its heredoc text.

    Each heredoc start on a command line is replaced by the word HEREDOC. Returns None when a
    heredoc never reaches its end marker line.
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
