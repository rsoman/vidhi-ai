"""Reading git diffs the same way everywhere: the loop stops, the changed lines of a review round
and the secret scan all need "which lines did this change add or remove, in which file".

Why one module: each of them once parsed `git diff` by hand and each got it wrong in its own way
(file names with spaces or accents, a line that starts with "++", the person's git settings,
a commit id that git read as an option). Fixing it once here fixes it for all.
"""

import re
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

# Diff options that make the output the same whatever the person's git settings: no context
# lines and no merging of nearby hunks (diff.interHunkContext would join them and add context),
# every file read as text (a -diff attribute or a NUL byte would otherwise hide its lines as
# "Binary files differ"), a/ and b/ name prefixes, no colour, no external diff or text conversion
# tools, no rename detection, and file names as they are (only control characters, quotes and
# backslashes are still quoted, which _unquote reads).
FIXED_FORMAT = (
    "-c",
    "core.quotePath=false",
    "diff",
    "--unified=0",
    "--inter-hunk-context=0",
    "--text",
    "--no-renames",
    "--src-prefix=a/",
    "--dst-prefix=b/",
    "--no-ext-diff",
    "--no-textconv",
    "--no-color",
)
# "@@ -old[,count] +new[,count] @@": where the hunk starts in the new file, and how many lines.
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
# C-style escapes git uses inside a quoted file name.
ESCAPES = {"t": "\t", "n": "\n", '"': '"', "\\": "\\", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}


@dataclass(frozen=True)
class DiffLine:
    """One added or removed line: its file, whether it was added, its number and its text.

    number counts in the new file for an added line, and in the old file for a removed one.
    """

    file: str
    added: bool
    number: int
    text: str


@dataclass(frozen=True)
class Hunk:
    """One changed block in the new file: its file, first line and number of lines (0 for a
    block that only removes lines)."""

    file: str
    start: int
    count: int


def run_git(repo: Path, *args: str) -> str:
    """Run one git command in repo and return what it printed, as text.

    Why one function: every part of the harness that asks git something goes through here, so the
    safety rules live in one place. The arguments are a list and no shell runs, so a file name can
    never be read as a command. check=True turns a git failure into CalledProcessError instead of
    an empty answer that would look like "nothing changed"; a missing git raises OSError.

    How: git's bytes are decoded here as UTF-8, never with the computer's own code page, which
    garbles accented file names on Windows. A byte that is not valid UTF-8 (a file saved in
    another encoding) is kept as a stand-in character ("surrogateescape"), so nothing is lost:
    two different files never read as equal, and encoding the text the same way gives back
    git's exact bytes. Line endings are left as they are for the same reason.
    """
    command = ["git", "-C", str(repo), *args]
    result = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        command,
        check=False,
        capture_output=True,
    )
    output = result.stdout.decode("utf-8", errors="surrogateescape")
    if result.returncode != 0:
        # Raised by hand so that callers get the error message as text, not bytes.
        message = result.stderr.decode("utf-8", errors="replace")
        raise subprocess.CalledProcessError(result.returncode, command, output, message)
    return output


def commit_id(repo: Path, revision: str) -> str:
    """The full id of the commit revision names, or ValueError if it names none.

    Why: commit ids come from agents and PR comments. --end-of-options makes git read the value as
    a revision, never as an option such as --output, and ^{commit} refuses anything else.
    """
    result = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        [  # noqa: S607
            "git",
            "-C",
            str(repo),
            "rev-parse",
            "--verify",
            "-q",
            "--end-of-options",
            f"{revision}^{{commit}}",
        ],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise ValueError(f"{revision} is not a commit in this repository")
    return result.stdout.strip()


def diff_text(repo: Path, base: str, head: str, *, from_merge_base: bool = False) -> str:
    """The diff from base to head in the fixed format, after resolving both commits.

    from_merge_base compares head with the point where it left base (`base...head`), so commits
    added to base later do not show up as changes. A PR wants that; one commit against its parent
    does not need it.

    Bytes are decoded as UTF-8 with replacement, so a file in another encoding is still read line
    by line instead of stopping the whole diff.
    """
    old, new = commit_id(repo, base), commit_id(repo, head)
    span = [f"{old}...{new}"] if from_merge_base else [old, new]
    result = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        ["git", "-C", str(repo), *FIXED_FORMAT, *span],  # noqa: S607
        capture_output=True,
        check=True,
    )
    return result.stdout.decode("utf-8", errors="replace")


def lines(diff: str) -> Iterator[DiffLine]:
    """Every added and removed line of a diff in the fixed format, with its file and number.

    How: a file section starts at "diff --git"; until its first "@@" only header lines follow,
    and the "--- a/<old>" and "+++ b/<new>" lines among them name the file (the new name, or the
    old one for a deleted file). Inside a hunk, every line that starts with "+" or "-" is content,
    even one that reads "+++", because headers only come before the first hunk. A context line
    (" ") is not reported but still moves both counters, in case a git version adds one despite
    the fixed format.
    """
    current = ""
    in_header = False
    old_number = new_number = 0
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            in_header = True
            current = ""
        elif in_header and line.startswith("--- "):
            current = _name(line[4:], "a/") or current
        elif in_header and line.startswith("+++ "):
            current = _name(line[4:], "b/") or current
        elif line.startswith("@@"):
            in_header = False
            match = HUNK.match(line)
            new_number = int(match.group(1)) if match else 0
            old_match = re.match(r"^@@ -(\d+)", line)
            old_number = int(old_match.group(1)) if old_match else 0
        elif in_header or not current:
            continue
        elif line.startswith("+"):
            yield DiffLine(current, True, new_number, line[1:])
            new_number += 1
        elif line.startswith("-"):
            yield DiffLine(current, False, old_number, line[1:])
            old_number += 1
        elif line.startswith(" "):
            old_number += 1
            new_number += 1


def hunks(diff: str) -> Iterator[Hunk]:
    """Every hunk of a diff in the fixed format, as the line range it covers in the new file.

    Why: the round 2 "untouched code" rule compares a finding's lines with the ranges the fixes
    changed. How: the "+++ b/<new>" header names the file (none for a deleted file, whose hunks are
    skipped); each "@@ ... +start[,count] @@" line gives the range, with a missing count meaning one
    line. The fixed format has no context, so the range is exactly the changed lines.
    """
    current = ""
    in_header = False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            in_header = True
            current = ""
        elif in_header and line.startswith("+++ "):
            current = _name(line[4:], "b/") or ""
        elif line.startswith("@@"):
            in_header = False
            match = HUNK.match(line)
            if match and current:
                yield Hunk(current, int(match.group(1)), int(match.group(2) or "1"))


def _name(value: str, prefix: str) -> str:
    """The file name from a "---" or "+++" header value, or "" for /dev/null.

    Git may quote the name ("b/a\\tb.py") and may end the line with a tab; both are undone here.
    """
    value = value.rstrip("\t")
    if value == "/dev/null":
        return ""
    if value.startswith('"') and value.endswith('"'):
        value = _unquote(value[1:-1])
    return value.removeprefix(prefix)


def _unquote(text: str) -> str:
    """Undo git's C-style quoting of a file name.

    How: a backslash starts an escape; three octal digits are one byte (git writes non-ASCII
    bytes that way when core.quotePath is on), the other letters are the usual C escapes. The
    bytes are then decoded as UTF-8.
    """
    out = bytearray()
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            following = text[index + 1]
            octal = text[index + 1 : index + 4]
            if len(octal) == 3 and all(c in "01234567" for c in octal):
                out.append(int(octal, 8))
                index += 4
                continue
            out.extend(ESCAPES.get(following, following).encode())
            index += 2
            continue
        out.extend(char.encode())
        index += 1
    return out.decode("utf-8", errors="replace")


def replace_folder_from(repo: Path, ref: str, folder: str) -> None:
    """Replace the checkout's folder with ref's copy of it; a folder ref lacks stays absent.

    How:
    1. delete the checkout's copy, tracked or not, so nothing of it is left;
    2. if ref has the folder (`git cat-file -e ref:folder`), check it out from ref.
    A git failure raises CalledProcessError.
    """
    target = repo / folder
    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target)
    elif target.exists() or target.is_symlink():
        target.unlink()
    exists = subprocess.run(  # noqa: S603 (fixed command, ref and folder as arguments)
        ["git", "-C", str(repo), "cat-file", "-e", f"{ref}:{folder}"],  # noqa: S607
        capture_output=True,
        check=False,
    )
    if exists.returncode == 0:
        subprocess.run(  # noqa: S603
            ["git", "-C", str(repo), "checkout", ref, "--", folder],  # noqa: S607
            capture_output=True,
            check=True,
        )


def tracked_files(repo: Path) -> list[str]:
    """Every file git tracks in repo, as paths with forward slashes, in git's order.

    How: `ls-files -z` separates names with a NUL byte, so a name with a space or a newline in it
    is not split, and git does not quote it.
    """
    return [name for name in run_git(repo, "ls-files", "-z").split("\0") if name]


def working_state(repo: Path) -> str:
    """What `git status --porcelain` says: one line per changed, deleted or new (not ignored) file.

    Compared before and after a run, an unchanged text proves the run touched no file, even in a
    checkout that was not clean to begin with.
    """
    return run_git(repo, "status", "--porcelain")
