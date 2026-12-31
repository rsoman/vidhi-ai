"""Looks for keys and tokens in everything a push would publish."""

import hashlib
import os
import secrets
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git_publish import git, stream_git
from vidhi.adapters.secret_scanner import scan_patch, scan_text
from vidhi.core.secret_scan import SECRET_FILES

SECRET_FILE = "file that usually holds secrets"  # noqa: S105 (a kind of finding)
MESSAGE = "commit message"
# Marks where a part of the text starts. The random end means nothing in a project can pose as it.
START = f"\x01{secrets.token_hex(8)}:"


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
    chosen = revisions or ("HEAD",)
    found = [*_in_changes(root, chosen), *_in_messages(root, chosen), *_named_files(root, chosen)]
    if "--all" in chosen:
        found += _tags(root)
    return list(dict.fromkeys(found))


def _in_changes(root: Path, revisions: tuple[str, ...]) -> list[Finding]:
    """The findings in the lines the commits add."""
    log = ("log", "-p", "--diff-merges=separate", "--root", "--text", "--no-textconv")
    shape = ("--no-ext-diff", "--no-renames", "--no-color", "--src-prefix=a/", "--dst-prefix=b/")
    pretty = ("--format=medium", "--no-abbrev-commit", "--no-decorate", "--date=default")
    lines = stream_git(root, *log, *shape, *pretty, *revisions, "--")
    # NUL bytes are taken out, so text saved as UTF-16 is read too.
    hits = scan_patch(line.replace("\0", "") + "\n" for line in lines)
    return [Finding(hit.commit[:10], hit.file, hit.line, hit.kind) for hit in hits]


def _in_messages(root: Path, revisions: tuple[str, ...]) -> list[Finding]:
    """The findings in the commit messages."""
    lines = stream_git(root, "log", f"--format={START}%H%n%B", *revisions, "--")
    return _in_text(lines, MESSAGE, lambda name: (name[:10], MESSAGE))


def _named_files(root: Path, revisions: tuple[str, ...]) -> Iterator[Finding]:
    """The files whose name says they hold secrets. Names are read unquoted."""
    pretty = f"--format={START}%H"
    log = ("log", "-z", "--name-only", "--diff-merges=separate", "--root", "--no-renames", pretty)
    commit = ""
    for part in "".join(stream_git(root, *log, *revisions, "--")).split("\0"):
        name = part.lstrip("\n")
        if name.startswith(START):
            commit, _, name = name[len(START) :].partition("\n")
            commit, name = commit[:10], name.lstrip("\n")
        if name and SECRET_FILES.search(name):
            yield Finding(commit, name, 0, SECRET_FILE)


def _tags(root: Path) -> list[Finding]:
    """The findings in tag messages, and in files a tag points at directly."""
    listed = git(root, "for-each-ref", "--format=%(refname:short) %(objecttype)", "refs/tags")
    lines: list[str] = []
    for entry in listed.splitlines():
        name, kind_of = entry.rsplit(" ", 1)
        if kind_of != "commit":
            text = git(root, "cat-file", "-p", f"refs/tags/{name}")
            lines += [START + name, *text.splitlines()]
    return _in_text(iter(lines), "tag", lambda name: ("tag", name))


def _in_text(
    lines: Iterator[str], otherwise: str, place: Callable[[str], tuple[str, str]]
) -> list[Finding]:
    """Scan marked text, and say for each finding which marked part it is in. A marker line
    starts each part; place turns its name into a commit and a file."""
    starts: list[tuple[int, str]] = []

    def marked() -> Iterator[str]:
        """The lines as the scanner reads them, noting where each part starts."""
        for number, line in enumerate(lines, 1):
            if line.startswith(START):
                starts.append((number, line[len(START) :]))
                yield "\n"
            else:
                yield line + "\n"

    found: list[Finding] = []
    for hit in scan_text(marked()):
        name = next((n for first, n in reversed(starts) if first <= hit.line), otherwise)
        commit, file = place(name)
        found.append(Finding(commit, file, 0, hit.kind))
    return found


def new_folder_tree(root: Path) -> str:
    """The tree a first commit would take, leaving out ignored files. It is staged in a throwaway
    index, so the folder's own stays as it was."""
    with tempfile.TemporaryDirectory() as folder:
        env = {"GIT_INDEX_FILE": os.path.join(folder, "index")}
        git(root, "add", "-A", env=env)
        return git(root, "write-tree", env=env).strip()


def search_new_folder(root: Path, tree: str) -> list[Finding]:
    """The findings in a tree that is not committed yet."""
    identity = {
        f"GIT_{who}_{what}": "vidhi"
        for who in ("AUTHOR", "COMMITTER")
        for what in ("NAME", "EMAIL")
    }
    commit = git(root, "commit-tree", tree, "-m", "search", env=identity).strip()
    return [
        Finding("not committed yet", f.file, f.line, f.kind) for f in search_history(root, commit)
    ]
