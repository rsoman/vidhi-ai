"""Looks for keys and tokens in everything a push would publish."""

import hashlib
import os
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git_publish import stream_git
from vidhi.core.secret_scan import SECRET_FILES, secret_kinds

SECRET_FILE = "file that usually holds secrets"  # noqa: S105 (a kind of finding)
MESSAGE = "commit message"
# Marks where a commit starts in the log. Git never prints this byte in a diff's own lines.
START = "\x01"
END = "\x02"


@dataclass(frozen=True)
class Finding:
    """One secret-looking thing: its commit, file, line and kind. Never the value."""

    commit: str
    file: str
    line: int
    kind: str

    @property
    def id(self) -> str:
        """A short name for this one finding, for confirming it."""
        text = f"{self.commit}:{self.file}:{self.line}:{self.kind}"
        return hashlib.sha256(text.encode()).hexdigest()[:10]


def search_history(root: Path, *revisions: str) -> list[Finding]:
    """Every finding in the commits of the revisions (the current branch when none is given)."""
    log = (
        "log",
        "-p",
        "--diff-merges=separate",
        "--root",
        "--text",
        "--no-textconv",
        "--no-ext-diff",
    )
    shape = ("--no-renames", "--no-color", "--src-prefix=a/", "--dst-prefix=b/")
    pretty = f"--format={START}%H%n%B{END}"
    lines = stream_git(root, *log, *shape, pretty, *(revisions or ("HEAD",)), "--")
    found = [*_findings(lines), *_named_files(root, revisions or ("HEAD",))]
    if "--all" in revisions:
        found += _tags(root)
    return list(dict.fromkeys(found))


def _named_files(root: Path, revisions: tuple[str, ...]) -> Iterator[Finding]:
    """The files whose name says they hold secrets. Names are read unquoted."""
    pretty = f"--format={START}%H"
    log = ("log", "-z", "--name-only", "--diff-merges=separate", "--root", "--no-renames", pretty)
    commit = ""
    for part in "".join(stream_git(root, *log, *revisions, "--")).split("\0"):
        name = part.lstrip("\n")
        if name.startswith(START):
            commit, _, name = name[1:].partition("\n")
            commit, name = commit[:10], name.lstrip("\n")
        if name and SECRET_FILES.search(name):
            yield Finding(commit, name, 0, SECRET_FILE)


def _tags(root: Path) -> list[Finding]:
    """The findings in tag messages, and in files a tag points at directly."""
    found: list[Finding] = []
    listed = _git(root, {}, "for-each-ref", "--format=%(refname:short) %(objecttype)", "refs/tags")
    for entry in listed.splitlines():
        name, kind_of = entry.rsplit(" ", 1)
        if kind_of == "commit":
            continue
        text = _git(root, {}, "cat-file", "-p", f"refs/tags/{name}")
        found += [Finding("tag", name, 0, kind) for kind in secret_kinds(text)]
    return found


def new_folder_tree(root: Path) -> str:
    """The tree a first commit would take, leaving out ignored files. It is staged in a throwaway
    index, so the folder's own stays as it was."""
    with tempfile.TemporaryDirectory() as folder:
        env = {"GIT_INDEX_FILE": os.path.join(folder, "index")}
        _git(root, env, "add", "-A")
        return _git(root, env, "write-tree").strip()


def search_new_folder(root: Path, tree: str) -> list[Finding]:
    """The findings in a tree that is not committed yet."""
    identity = {
        f"GIT_{who}_{what}": "vidhi"
        for who in ("AUTHOR", "COMMITTER")
        for what in ("NAME", "EMAIL")
    }
    commit = _git(root, identity, "commit-tree", tree, "-m", "search").strip()
    return [
        Finding("not committed yet", f.file, f.line, f.kind) for f in search_history(root, commit)
    ]


def _git(root: Path, env: dict[str, str], *args: str) -> str:
    """One git command with these variables added."""
    return subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        ["git", "-C", str(root), *args],  # noqa: S607
        env={**os.environ, **env},
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    ).stdout


def _findings(lines: Iterator[str]) -> Iterator[Finding]:
    """Read the log line by line: messages, then each file's added lines."""
    commit, file, number, in_message, in_header = "", "", 0, False, False
    for line in lines:
        if line.startswith(START):
            commit, in_message, file = line[1:11], True, ""
        elif in_message:
            in_message = not line.endswith(END)
            for kind in secret_kinds(line):
                yield Finding(commit, MESSAGE, 0, kind)
        elif line.startswith("diff --git "):
            in_header, file = True, line.rsplit(" b/", 1)[-1]
        elif line.startswith("@@"):
            in_header = False
            number = int(line.split(" +", 1)[1].split(",")[0].split(" ")[0])
        elif not in_header and line.startswith("+"):
            # NUL bytes are taken out, so text saved as UTF-16 is read too.
            for kind in secret_kinds(line[1:].replace("\0", "")):
                yield Finding(commit, file, number, kind)
            number += 1
