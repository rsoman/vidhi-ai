"""Recognises the ways a shell or an interpreter is started, so the tool guard can read its code.

An agent can run code through a shell or an interpreter in many spellings: `bash -lc`, `sh -ec`,
`python3.12 -c`, `/usr/bin/python3 -Ic`, `python.exe`, `pwsh -Command`, `cmd /c`. The guard must
see the code in every one of them, or a single unusual spelling walks past all its checks. This
module answers three questions about a command's words, and nothing else:

1. Which family of shell or interpreter does a word name (`interpreter`)?
2. What inline code do the words give it, and can that code be read as text (`inline_code`)?
3. Would it read its code from a pipe instead, where the guard cannot see it (`reads_stdin`)?

The guard (vidhi.core.guard) decides what to do with the answers. Everything here is plain text
work on words already split the way the shell splits them, with no outside system.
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
    """The family of shell or interpreter a word names, or None when it names none.

    How: backslashes become slashes so a Windows path splits too, the last part is taken, lower
    cased (Windows ignores case), and a trailing `.exe` is dropped; the result must match one of
    the family patterns whole, so `python3.12` matches but `python_tools` does not.
    """
    name = word.replace("\\", "/").rsplit("/", 1)[-1].lower().removesuffix(".exe")
    return next((family for family, pattern in FAMILIES if pattern.fullmatch(name)), None)


def inline_code(family: str, words: list[str]) -> tuple[str | None, bool]:
    """The inline code the words give the program in words[0], and whether it cannot be read.

    Returns (code, unreadable). code is None when the words give no inline code (a script by name,
    or nothing). unreadable is True for a form whose code is not plain text, such as PowerShell's
    encoded command, or code read from the pipe on purpose (`-Command -`).

    How: every word after the program is tried against the family's inline-code flag, not only the
    leading options. That errs towards finding code where there is none (an argument of a script
    that happens to look like a flag), which only means a harmless string gets checked. The code is
    the part joined to the flag, if any, followed by the remaining words, joined with spaces.
    """
    if family == "powershell":
        return _powershell_code(words[1:])
    flag = INLINE_FLAG[family]
    for index, word in enumerate(words[1:], start=1):
        found = flag.fullmatch(word)
        if found:
            joined = [found.group(1)] if found.group(1) else []
            return " ".join(joined + words[index + 1 :]), False
    return None, False


def reads_stdin(family: str, words: list[str]) -> bool:
    """Whether the program in words[0] would read its code from a pipe: no inline code and no
    script named, or a shell told to read standard input (`bash -s`, a lone `-`).

    Used only for a program that receives a pipe; `cat data.csv | python3 count.py` names a script,
    so it is not reading code from the pipe.
    """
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
    """PowerShell's inline code: what follows -Command, nothing for -File, or the plain words.

    How, left to right, the way PowerShell itself reads its parameters:
    1. -Command (or any start of it, such as -c): the remaining words are the code; `-` means read
       it from the pipe, which cannot be checked;
    2. -EncodedCommand or -EncodedArguments (-e, -enc, -ec, -ea): the code is not text, so it cannot
       be checked;
    3. -File: a script by name, no inline code, unless the name is `-` (the pipe again);
    4. a parameter known to take a value skips that value; any other parameter is a switch;
    5. a plain word: Windows PowerShell runs the remaining words as a command, so they are taken as
       code. pwsh would take a script name there instead, but checking it as text does no harm.
    """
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
    """Which PowerShell parameter a word is: "command", "encoded", "file", its lower-case name for
    any other parameter, or None for a plain word.

    PowerShell accepts -, -- or / before a name and any unambiguous start of it, so -c, -com and
    -Command are all the command parameter. "e" alone is taken as encoded, the form PowerShell
    itself resolves it to.
    """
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
