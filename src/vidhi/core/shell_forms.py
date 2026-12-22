"""Recognises the ways a shell or a program such as python can be given code, so the tool guard can
read it.
"""

import re

# Each family and the program names that belong to it. A name is the last part of the path, in
# lower case, without a trailing `.exe`, so `/usr/bin/python3.12` and `PYTHON.EXE` both match.
FAMILIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("posix", re.compile(r"bash|sh|zsh|dash")),
    # python, python3, python3.12, python3.13t (free-threaded), pythonw (Windows), py (the Windows
    # launcher), pypy and pypy3.
    ("python", re.compile(r"python(?:\d+(?:\.\d+)*)?[tw]?|pythonw|py|pypy(?:\d+(?:\.\d+)*)?")),
    ("node", re.compile(r"node|nodejs")),
    ("perl", re.compile(r"perl(?:\d+(?:\.\d+)*)?")),
    ("ruby", re.compile(r"ruby(?:\d+(?:\.\d+)*)?")),
    ("powershell", re.compile(r"pwsh|pwsh-preview|powershell")),
    ("cmd", re.compile(r"cmd")),
)
# The families whose inline code is itself a list of commands, which the guard checks one by one.
SHELLS = frozenset({"posix", "powershell", "cmd"})

# The flag that gives inline code, per family. Group 1, when present, is code joined to the flag
# itself, as in `perl -e'print 1'` or `python -cprint(1)`.
INLINE_FLAG: dict[str, re.Pattern[str]] = {
    # Any short-flag cluster with c in it: -c, -lc, -ec, -xc. The shell takes the next word.
    "posix": re.compile(r"-[A-Za-z]*c[A-Za-z]*()"),
    # A short-flag cluster that reaches c: -c, -Ic, -Bc; the rest of the word is code.
    "python": re.compile(r"-[A-Za-z]*?c(.*)", re.DOTALL),
    # -e, -p, -pe, --eval, --print, --eval=code.
    "node": re.compile(r"(?:-[A-Za-z]*[ep]|--eval|--print)(?:=(.*))?", re.DOTALL),
    # -e, -E, -ne, -lne, and code joined to the flag: -e'print 1'.
    "perl": re.compile(r"-[A-Za-z]*?[eE](.*)", re.DOTALL),
    "ruby": re.compile(r"-[A-Za-z]*?e(.*)", re.DOTALL),
    # /c, /k and /r, in any case; the command may be joined to the flag: /cdir.
    "cmd": re.compile(r"/[ckrCKR](.*)", re.DOTALL),
}

# Options whose value is the next word, per family, so the value is not taken for a script name
# when deciding whether code comes from a pipe.
VALUE_OPTIONS: dict[str, frozenset[str]] = {
    "posix": frozenset({"-o", "+o", "-O", "+O", "--rcfile", "--init-file"}),
    "python": frozenset({"-X", "-W", "--check-hash-based-pycs"}),
    "node": frozenset({"-r", "--require", "--import", "--loader", "--input-type", "-C"}),
    "perl": frozenset({"-I", "-M", "-m"}),
    "ruby": frozenset({"-I", "-r", "-C"}),
    "cmd": frozenset(),
}

# PowerShell takes any unambiguous start of a parameter name, after -, -- or /. These are the
# parameters that take a value, in the spellings an agent might use, so the value is skipped.
POWERSHELL_VALUE_PARAMETERS = frozenset(
    {
        "executionpolicy",
        "ex",
        "ep",
        "windowstyle",
        "w",
        "version",
        "v",
        "inputformat",
        "inp",
        "if",
        "outputformat",
        "o",
        "of",
        "workingdirectory",
        "wd",
        "configurationname",
        "config",
        "settingsfile",
        "settings",
        "custompipename",
    }
)


def interpreter(word: str) -> str | None:
    """Which kind of shell or program a word names, or None."""
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")
    return next((family for family, pattern in FAMILIES if pattern.fullmatch(name)), None)


def inline_code(family: str, words: list[str]) -> tuple[str | None, bool]:
    """The code typed on the command line, and whether it is in a form that cannot be read."""
    if family == "powershell":
        return _powershell_code(words[1:])
    flag = INLINE_FLAG[family]
    # Every word is tried, not only the first options. Checking harmless text is better than missing
    # code.
    for index, word in enumerate(words[1:], start=1):
        found = flag.fullmatch(word)
        if found:
            joined = [found.group(1)] if found.group(1) else []
            return " ".join(joined + words[index + 1 :]), False
    return None, False


def reads_stdin(family: str, words: list[str]) -> bool:
    """Whether the program would take its code from a pipe."""
    code, unreadable = inline_code(family, words)
    if code is not None or unreadable:
        return False
    if family == "powershell":
        return not any(_powershell_parameter(word) == "file" for word in words[1:])
    values = VALUE_OPTIONS[family]
    skip = False
    for word in words[1:]:
        if skip:
            skip = False
        elif word == "-" or (family == "posix" and re.fullmatch(r"-[A-Za-z]*s[A-Za-z]*", word)):
            return True
        elif word in values:
            skip = True
        elif family == "python" and word == "-m":
            return False  # runs a module by name
        elif not word.startswith("-" if family != "cmd" else "/"):
            return False  # the first plain word is the script
    return True


def _powershell_code(args: list[str]) -> tuple[str | None, bool]:
    """The code PowerShell is given on the command line, and whether it cannot be read."""
    index = 0
    while index < len(args):
        parameter = _powershell_parameter(args[index])
        rest = args[index + 1 :]
        if parameter == "command":
            return (None, True) if rest[:1] == ["-"] else (" ".join(rest), False)
        if parameter == "encoded":
            return None, True
        if parameter == "file":
            return (None, True) if rest[:1] in ([], ["-"]) else (None, False)
        if parameter is None:
            return " ".join(args[index:]), False
        index += 2 if parameter in POWERSHELL_VALUE_PARAMETERS else 1
    return None, False


def _powershell_parameter(word: str) -> str | None:
    """Which PowerShell option a word is, or None for a plain word."""
    found = re.fullmatch(r"(?:--?|/)([A-Za-z]+)(?::.*)?", word)
    if not found:
        return None
    name = found.group(1).lower()
    if "command".startswith(name):
        return "command"
    if (
        "encodedcommand".startswith(name)
        or "encodedarguments".startswith(name)
        or name in {"ec", "ea"}
    ):
        return "encoded"
    if "file".startswith(name):
        return "file"
    return name
