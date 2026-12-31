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
    log = ("log", "-p", "-m", "--root", "--text", "--no-textconv", "--no-ext-diff")
    shape = ("--no-renames", "--no-color", "--src-prefix=a/", "--dst-prefix=b/")
    pretty = f"--format={START}%H%n%B{END}"
    lines = stream_git(root, *log, *shape, pretty, *(revisions or ("HEAD",)), "--")
    return list(dict.fromkeys(_findings(lines)))


def search_new_folder(root: Path) -> list[Finding]:
    """The findings in the files a first commit would take, leaving out ignored ones. They are
    staged in a throwaway index, so the folder's own stays as it was."""
    with tempfile.TemporaryDirectory() as folder:
        env = {"GIT_INDEX_FILE": os.path.join(folder, "index")}
        _git(root, env, "add", "-A")
        tree = _git(root, env, "write-tree").strip()
        identity = {
            "GIT_AUTHOR_NAME": "vidhi",
            "GIT_AUTHOR_EMAIL": "vidhi@localhost",
            "GIT_COMMITTER_NAME": "vidhi",
            "GIT_COMMITTER_EMAIL": "vidhi@localhost",
        }
        commit = _git(root, env | identity, "commit-tree", tree, "-m", "search").strip()
        return [
            Finding("not committed yet", f.file, f.line, f.kind)
            for f in search_history(root, commit)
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
            if SECRET_FILES.search(file):
                yield Finding(commit, file, 0, SECRET_FILE)
        elif line.startswith("@@"):
            in_header = False
            number = int(line.split(" +", 1)[1].split(",")[0].split(" ")[0])
        elif not in_header and line.startswith("+"):
            for kind in secret_kinds(line[1:]):
                yield Finding(commit, file, number, kind)
            number += 1
