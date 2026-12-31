"""Git as the guided setup needs it to publish: reading history, copying and pushing."""

import io
import os
import subprocess
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import IO, cast

# Signs in with GitHub's own tool, never asks for a password, and ignores replaced objects, so
# what is read is what gets pushed.
SIGN_IN = ("-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential")
QUIET_ENV = {"GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1"}


class GitFailed(Exception):
    """A git command failed; the message is git's own."""


def git(root: Path, *args: str, env: Mapping[str, str] | None = None) -> str:
    """Run git in root, with these variables added, and return what it printed."""
    try:
        result = subprocess.run(  # noqa: S603 (git arguments as a list, no shell)
            ["git", "-C", str(root), *SIGN_IN, *args],  # noqa: S607
            env={**os.environ, **QUIET_ENV, **(env or {})},
            check=False,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as error:
        raise GitFailed(str(error)) from error
    if result.returncode != 0:
        raise GitFailed(result.stderr.strip())
    return result.stdout


def stream_git(root: Path, *args: str) -> Iterator[str]:
    """Git's output one line at a time, so a long history never has to fit in memory."""
    with subprocess.Popen(  # noqa: S603 (git arguments as a list, no shell)
        ["git", "-C", str(root), "-c", "core.quotePath=false", *args],  # noqa: S607
        env={**os.environ, **QUIET_ENV},
        stdout=subprocess.PIPE,
    ) as process:
        # Lines end at a line feed only, so a carriage return in a file does not split one.
        output = cast(IO[bytes], process.stdout)
        with io.TextIOWrapper(output, encoding="utf-8", errors="replace", newline="\n") as text:
            for line in text:
                yield line.rstrip("\n")
    if process.returncode != 0:
        raise GitFailed(f"git {args[0]} failed")


def push(root: Path, url: str, commit: str, branch: str) -> None:
    """Send one commit, by its id, to one branch: no tags, submodules or hooks."""
    target = f"{commit}:refs/heads/{branch}"
    git(root, "push", "--no-verify", "--no-follow-tags", "--recurse-submodules=no", url, target)
