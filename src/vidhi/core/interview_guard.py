"""What a terminal interview may not do: create an issue in any way but the harness's own command,
or touch the account that command keeps. Otherwise an issue could be created and never counted.
"""

import re
import shlex
from pathlib import Path
from typing import Any

from vidhi.core.issue_account import ACCOUNT_VARIABLE
from vidhi.core.shell_forms import SHELLS, inline_code, interpreter
from vidhi.core.shell_text import UnreadableCommand, read_command
from vidhi.core.shell_words import show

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
# The GraphQL address: the word "graphql", alone or at the end of a path or web address.
GRAPHQL = re.compile(r"(?:^|/)graphql/?$")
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
    try:
        # A heredoc's text is what gets written, such as the issue's body, so it is not a command.
        reading = read_command(command)
        lines, text = show(reading.commands), reading.text
    except UnreadableCommand:
        lines, text = command, ""
    if ACCOUNT_VARIABLE.lower() in re.sub(r"[\\'\"`]", "", lines).lower():
        return ACCOUNT_REASON
    return USE_COMMAND if _creates_issue(lines, text) else None


def _creates_issue(script: str, text: str = "") -> bool:
    """Whether the script, with its text blocks, opens an issue without the harness's command."""
    calls = _gh_calls(script)
    # The query can reach `gh api graphql` from another command, so look everywhere for it.
    asks_to_create = CREATE_QUERY.search(script) or CREATE_QUERY.search(text)
    if asks_to_create and any(_calls_graphql(arguments) for arguments in calls):
        return True
    return any(_gh_creates_issue(arguments) for arguments in calls)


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


def _gh_calls(script: str) -> list[list[str]]:
    """The words after each `gh` in the script, also in code that the script hands to a shell."""
    calls: list[list[str]] = []
    for words in _commands(script):
        for index, word in enumerate(words):
            if word == "eval":
                # `eval` runs all the words after it, so reading its code covers the rest.
                calls += _gh_calls(" ".join(words[index + 1 :]))
                break
            code = _shell_code(words, index)
            if code is not None:
                calls += _gh_calls(code)
            if _is_gh(words, index):
                calls.append(words[index + 1 :])
                break
    return calls


def _shell_code(words: list[str], index: int) -> str | None:
    """The code handed to a shell when the word at `index` starts one, or None."""
    family = interpreter(words[index])
    if family not in SHELLS:
        return None
    code, _unreadable = inline_code(family, words[index:])
    return code


def _is_gh(words: list[str], index: int) -> bool:
    """Whether the word at `index` runs gh, by its name or as a variable in front of `api`."""
    word = words[index]
    if Path(word).name.lower().removesuffix(".exe") == "gh":
        return True
    return word.startswith("$") and words[index + 1 : index + 2] == ["api"]


def _calls_graphql(arguments: list[str]) -> bool:
    """Whether the words after `gh` call the GraphQL address."""
    return "api" in arguments and any(GRAPHQL.search(word) for word in arguments)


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
