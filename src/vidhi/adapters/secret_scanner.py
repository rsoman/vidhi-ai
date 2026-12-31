"""Runs Betterleaks, the secret scanner, on text given to it. Nothing it finds is ever tried out
or sent anywhere, and only where it was found is kept."""

import functools
import json
import os
import re
import shutil
import subprocess
import sysconfig
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, cast

# Values are blanked, and no found key is checked with its provider.
QUIET = ("--redact", "--validate=false", "--analyze=false")
# Comments in a file cannot switch a finding off, and results come as one line of data each.
STRICT = ("--no-allow-signatures", "--jsonl", "--no-banner")
# The scanner's own settings from the computer are left out, so they cannot change the search.
OWN_SETTINGS = "BETTERLEAKS_"
# Betterleaks exits 1 when it found something.
CLEAN, FOUND = 0, 1


class ScanFailed(OSError):
    """The scan could not be done, so nothing may be taken as clean."""


@dataclass(frozen=True)
class Hit:
    """One thing that looks like a secret: where it is and what kind, never its value."""

    commit: str
    file: str
    line: int
    kind: str


def scan_patch(chunks: Iterable[str]) -> list[Hit]:
    """The findings in the added lines of `git log -p` output."""
    return _scan(("stdin", "--git-diff"), chunks)


def scan_text(chunks: Iterable[str]) -> list[Hit]:
    """The findings in plain text; the line is the line of that text."""
    return _scan(("stdin",), chunks)


def _program() -> str | None:
    """Betterleaks as installed beside this package."""
    return shutil.which("betterleaks", path=sysconfig.get_path("scripts"))


def _clean_environment() -> dict[str, str]:
    """The computer's variables without the scanner's own settings."""
    return {name: value for name, value in os.environ.items() if not name.startswith(OWN_SETTINGS)}


def _scan(mode: tuple[str, ...], chunks: Iterable[str]) -> list[Hit]:
    """Feed the text to the scanner and read what it found."""
    program = _program()
    if program is None:
        raise ScanFailed("The secret scanner betterleaks is not installed: reinstall vidhi.")
    env = _clean_environment()
    rules = _everything_rules(program)
    with tempfile.TemporaryDirectory(prefix="vidhi-scan-") as folder:
        config = Path(folder) / "rules.toml"
        config.write_text(rules, encoding="utf-8")
        command = [program, *mode, *QUIET, *STRICT, "--config", str(config)]
        # Results go to a file, so a long input and a long result cannot block each other.
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as errors:
            code = _feed(command, env, chunks, out, errors)
            out.seek(0)
            hits, finished = _results(out)
            # Exit code 1 also means a failure, so only a scan that says it finished is taken.
            if not finished or code not in (CLEAN, FOUND) or (code == FOUND and not hits):
                errors.seek(0)
                said = errors.read().decode("utf-8", errors="replace").strip()
                raise ScanFailed(f"The secret scan did not finish: {said[-500:]}")
            return hits


def _results(out: IO[bytes]) -> tuple[list[Hit], bool]:
    """The findings the scanner wrote, and whether it says it looked at everything."""
    hits: list[Hit] = []
    finished = False
    for line in out:
        record = cast(dict[str, Any], json.loads(line))
        if "finding" in record:
            hits.append(_hit(cast(dict[str, Any], record["finding"])))
        elif "scan" in record:
            finished = cast(dict[str, Any], record["scan"]).get("state") == "complete"
    return hits, finished


def _feed(
    command: list[str], env: dict[str, str], chunks: Iterable[str], out: IO[bytes], err: IO[bytes]
) -> int:
    """Run the scanner, write the text to it and give its exit code."""
    with subprocess.Popen(  # noqa: S603 (the installed scanner, arguments as a list)
        command, env=env, stdin=subprocess.PIPE, stdout=out, stderr=err
    ) as process:
        stdin = cast(IO[bytes], process.stdin)
        for chunk in chunks:
            stdin.write(chunk.encode("utf-8", errors="replace"))
    return process.returncode


@functools.cache
def _everything_rules(program: str) -> str:
    """The scanner's own rules, without its list of files it would skip (lock files, vendored
    code and the like), because those are pushed too. Read once, as they do not change."""
    env = _clean_environment()
    shown = subprocess.run(  # noqa: S603 (the installed scanner, fixed arguments)
        [program, "config", "show"], env=env, capture_output=True, encoding="utf-8", check=False
    )
    text, changed = re.subn(
        r"^prefilter = '''.*?'''", "prefilter = 'false'", shown.stdout, count=1, flags=re.S | re.M
    )
    if shown.returncode != CLEAN or changed != 1:
        raise ScanFailed("The secret scanner's rules could not be read.")
    return text


def _hit(finding: dict[str, Any]) -> Hit:
    """One finding of the scanner's output."""
    where = cast(dict[str, Any], finding.get("location") or {})
    about = cast(dict[str, Any], finding.get("attributes") or {})
    return Hit(
        str(about.get("git.sha", "")),
        str(where.get("path", "")),
        int(where.get("start_line", 0)),
        str(finding.get("rule_id", "secret")).replace("-", " "),
    )
