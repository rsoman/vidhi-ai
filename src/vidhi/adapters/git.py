"""Runs git and reads its diffs, the same way everywhere."""

import os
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
    """One added or removed line, with its file and line number. A removed line
    uses its old number.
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


def run_git(repo: Path, *args: str, added_env: dict[str, str] | None = None) -> str:
    """Run one git command, with these environment variables added, and return its output. A git
    failure raises, so it never looks like "nothing changed".
    """
    command = ["git", "-C", str(repo), *args]
    result = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        command,
        check=False,
        capture_output=True,
        env={**os.environ, **(added_env or {})},
    )
    # Read as UTF-8, not the Windows default. Bytes that are not valid are kept, so no two files
    # read as equal.
    output = result.stdout.decode("utf-8", errors="surrogateescape")
    if result.returncode != 0:
        # Raised by hand so that callers get the error message as text, not bytes.
        message = result.stderr.decode("utf-8", errors="replace")
        raise subprocess.CalledProcessError(result.returncode, command, output, message)
    return output


def commit_id(repo: Path, revision: str) -> str:
    """The full id of a commit, or ValueError. The name may come from an agent, so it is never read
    as a git option.
    """
    result = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        [  # noqa: S607
            "git",
            "-C",
            str(repo),
            "rev-parse",
            "--verify",
            "-q",
            # Stops git from reading the name as an option.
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
    """The changes from base to head. from_merge_base leaves out changes made on base since head
    branched off.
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
    """Every added and removed line in a diff, with its file and number."""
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
    """The line ranges changed in each file of a diff."""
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
    """The file name from a diff header line, or "" for a missing file."""
    value = value.rstrip("\t")
    if value == "/dev/null":
        return ""
    if value.startswith('"') and value.endswith('"'):
        value = _unquote(value[1:-1])
    return value.removeprefix(prefix)


def _unquote(text: str) -> str:
    """Turn a quoted file name from git back into the real name."""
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
    """Replace a folder in the checkout with ref's copy. If ref has no such folder, it stays
    deleted.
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
    """Every file git tracks in the repository."""
    return [name for name in run_git(repo, "ls-files", "-z").split("\0") if name]


def working_state(repo: Path) -> str:
    """Git's list of changed and new files. If it is the same before and after a run, the run
    touched nothing.
    """
    return run_git(repo, "status", "--porcelain")


def uncommitted_files(repo: Path) -> list[str]:
    """The files that differ from the last commit, new ones included. Ignored files and the
    settings folder do not count."""
    where = (":/", ":(top,exclude).harness")
    words = ("status", "--porcelain", "-z", "--untracked-files=all", "--no-renames", "--", *where)
    return [entry[3:] for entry in run_git(repo, *words).split("\0") if entry]


# The team's work or a hook tool may set hooks that would run on this machine, with its keys.
NO_HOOKS = ("-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false")


def add_worktree(
    repo: Path, folder: Path, commit: str, added_env: dict[str, str] | None = None
) -> None:
    """Check a commit out into a second folder, running no git hook."""
    words = (*NO_HOOKS, "worktree", "add", "--detach", "-q", str(folder), commit)
    run_git(repo, *words, added_env=added_env)


def export_commit(repo: Path, folder: Path, index: Path) -> None:
    """Write the files of the checked-out commit into an empty folder. It uses an index of its own,
    so the checkout is not touched, and no git hook runs."""
    own_index = {"GIT_INDEX_FILE": str(index)}
    run_git(repo, *NO_HOOKS, "read-tree", "HEAD", added_env=own_index)
    prefix = f"--prefix={folder.as_posix()}/"
    run_git(repo, *NO_HOOKS, "checkout-index", "--all", "--force", prefix, added_env=own_index)
