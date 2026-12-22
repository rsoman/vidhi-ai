"""What a terminal interview may not do: create an issue in any way but the harness's own command,
or touch the account that command keeps. Otherwise an issue could be created and never counted.
"""

import re
import shlex
from pathlib import Path
from typing import Any

from vidhi.core.heredoc import split_heredocs
from vidhi.core.issue_account import ACCOUNT_VARIABLE
from vidhi.core.shell_forms import SHELLS, inline_code, interpreter

SHELL_TOOLS = ("Bash", "PowerShell")
USE_COMMAND = "In the terminal interview, create issues only with `harness-issue create`."
ACCOUNT_REASON = f"Commands may not name {ACCOUNT_VARIABLE}: it is the harness's account."
# The names connected tools give to "create an issue", such as mcp__github__create_issue.
CREATE_TOOL = re.compile(r"(?:create_(?:an_)?issue|issue_create|issue_write)$", re.IGNORECASE)
# The address of a repository's list of issues; posting to it opens a new one. The repository is
# "owner/name", or a variable such as $REPO that holds both.
ISSUE_LIST = re.compile(r"(?:^|/)repos/(?:[^/\s]+/[^/\s]+|[^/\s]*\$[^/\s]*)/issues/?(?:\?\S*)?$")
# Options of `gh issue` whose value is the next word.
REPOSITORY_OPTIONS = ("-R", "--repo")
CREATE_QUERY = re.compile(r"\bcreateIssue\b")
# Options of `gh api` that send data, which makes the request a write unless a method says not.
SENDS_DATA = re.compile(r"(?:-[fF]|--field|--raw-field|--input)(?:=|$)|-[fF].+")
METHOD = re.compile(r"(?:-X|--method)=?(.*)")
# Characters that end one command and start the next.
OPERATORS = "();<>|&\n"


def interview_refusal(tool_name: str, tool_input: dict[str, Any]) -> str | None:
    """Why the terminal interview may not make this tool call, or None."""
    if tool_name.startswith("mcp__"):
        return USE_COMMAND if CREATE_TOOL.search(tool_name) else None
    command = tool_input.get("command")
    if tool_name not in SHELL_TOOLS or not isinstance(command, str):
        return None
    split = split_heredocs(command)
    # A heredoc's text is what gets written, such as the issue's body, so it is not a command.
    lines, text = (command, "") if split is None else split
    if ACCOUNT_VARIABLE.lower() in re.sub(r"[\\'\"`]", "", lines).lower():
        return ACCOUNT_REASON
    creates = _creates_issue(lines) or _sends_create_query(lines, text)
    return USE_COMMAND if creates else None


def _creates_issue(script: str) -> bool:
    """Whether any command in the script opens an issue without the harness's command."""
    return any(_words_create_issue(words) for words in _commands(script))


def _sends_create_query(script: str, text: str) -> bool:
    """Whether a text block asking to create an issue can be fed to `gh api graphql`."""
    if not CREATE_QUERY.search(text):
        return False
    return any("api" in words and "graphql" in words for words in _commands(script))


def _commands(script: str) -> list[list[str]]:
    """The script's commands, each as its words. Quoted text stays one word."""
    # A line ending in \ (or ` in PowerShell) carries on to the next one.
    joined = re.sub(r"[\\`]\r?\n", " ", script)
    lexer = shlex.shlex(joined, posix=True, punctuation_chars=OPERATORS)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        words = list(lexer)
    except ValueError:
        words = joined.split()
    commands: list[list[str]] = [[]]
    for word in words:
        if word and all(char in OPERATORS for char in word):
            commands.append([])
        else:
            commands[-1].append(word)
    return commands


def _words_create_issue(words: list[str]) -> bool:
    """Whether one command opens an issue, directly or inside a shell's inline code."""
    for index, word in enumerate(words):
        family = interpreter(word)
        if family in SHELLS:
            code, _unreadable = inline_code(family, words[index:])
            if code is not None and _creates_issue(code):
                return True
        if Path(word).name.lower().removesuffix(".exe") == "gh":
            return _gh_creates_issue(words[index + 1 :])
    return False


def _gh_creates_issue(arguments: list[str]) -> bool:
    """Whether the words after `gh` open an issue."""
    if "issue" in arguments:
        after = arguments[arguments.index("issue") + 1 :]
        if _first_word(after) in ("create", "new"):
            return True
    if "api" not in arguments:
        return False
    if any(CREATE_QUERY.search(word) for word in arguments):
        return True
    return any(ISSUE_LIST.search(word) for word in arguments) and _writes(arguments)


def _first_word(arguments: list[str]) -> str:
    """The first word that is not an option or an option's value, or an empty string."""
    words = iter(arguments)
    for word in words:
        if word in REPOSITORY_OPTIONS:
            next(words, None)
        elif not word.startswith("-"):
            return word
    return ""


def _writes(arguments: list[str]) -> bool:
    """Whether a `gh api` call sends a write. A named method decides; else sending data does."""
    for index, word in enumerate(arguments):
        found = METHOD.fullmatch(word)
        if found:
            method = found.group(1) or "".join(arguments[index + 1 : index + 2])
            return method.upper() == "POST"
    return any(SENDS_DATA.match(word) for word in arguments)
