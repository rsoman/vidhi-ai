"""Secret values: masking what the harness posts, and the PR scan (spec 001 AC27, AC28).

The guard (port 2) stops agents from reading secret files. This module is the backstop for a
value that got out anyway: every comment the harness posts is masked, and `harness-secret-scan`
fails a PR whose added lines hold a value that looks like a secret.

The patterns are well-known formats only (private key blocks, GitHub, Anthropic, AWS and Slack
tokens), so ordinary text is never touched. No new tool: gitleaks would be new tech (ADR 0001
section 2). GitHub push protection is an extra layer where the repository has it.
"""

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# Each pattern matches the whole secret, so mask() can replace exactly that span.
SECRET_VALUES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "private key",
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:.*?-----END [A-Z ]*PRIVATE KEY-----|.*)",
            re.DOTALL,
        ),
    ),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})")),
    ("Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
)
MASK = "[masked]"


@dataclass(frozen=True)
class SecretHit:
    """Where a secret-looking value was added: file, line and kind; never the value itself."""

    file: str
    line: int
    kind: str


def mask(text: str) -> str:
    """The text with every value that looks like a secret replaced by [masked] (AC28).

    Why: a secret that reaches a PR comment is public to everyone who can read the PR, and the
    edit history keeps it after a fix. Masking before posting means it never gets there.
    """
    for _, pattern in SECRET_VALUES:
        text = pattern.sub(MASK, text)
    return text


def scan_added_lines(repo: Path, *, base: str, head: str) -> list[SecretHit]:
    """Every line added between base and head that holds a secret-looking value (AC27).

    How:
    1. resolve both commits first, so a value such as "--output=x" is refused, not run;
    2. ask git for the diff with no context lines in a fixed format (whatever the person's git
       settings), and follow the "+++ b/<file>" and "@@ ... +<start>" lines to know the file and
       the line number of each added line;
    3. test each added line against the patterns, and record the file, line and kind only.
    Removed lines are skipped: taking a secret out is the fix, not the problem.
    """
    base_id, head_id = _commit_id(repo, base), _commit_id(repo, head)
    diff = subprocess.run(  # noqa: S603 (fixed git arguments, no shell)
        [  # noqa: S607
            "git",
            "-C",
            str(repo),
            "diff",
            "--unified=0",
            "--no-renames",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            "--no-ext-diff",
            "--no-textconv",
            "--no-color",
            base_id,
            head_id,
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    hits: list[SecretHit] = []
    current = ""
    line_number = 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            # "+++ b/<file>" names the new file; "+++ /dev/null" is a deletion (no added lines).
            current = line[6:].rstrip("\t") if line.startswith("+++ b/") else ""
        elif line.startswith("@@"):
            # "@@ -old +start,count @@": the next added line has number start.
            new = line.split(" ")[2].lstrip("+")
            line_number = int(new.partition(",")[0])
        elif line.startswith("+") and current:
            for kind, pattern in SECRET_VALUES:
                if pattern.search(line[1:]):
                    hits.append(SecretHit(current, line_number, kind))
                    break
            line_number += 1
    return hits


def _commit_id(repo: Path, revision: str) -> str:
    """The full id of the commit revision names, or ValueError. --end-of-options keeps a value
    that starts with "-" from being read as a git option.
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
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise ValueError(f"{revision} is not a commit in this repository")
    return result.stdout.strip()


def main() -> None:
    """Console entry point `harness-secret-scan --base SHA [--head SHA]`, run by test-guard.yml.

    Exit codes: 0 nothing found, 1 secret-looking values added (each printed as file:line and
    kind, never the value), 2 a commit could not be resolved.
    """
    parser = argparse.ArgumentParser(description="Fail if a PR adds a secret (spec 001 AC27).")
    parser.add_argument("--base", required=True, help="the PR's base commit")
    parser.add_argument("--head", default="HEAD")
    args = parser.parse_args()
    try:
        hits = scan_added_lines(Path.cwd(), base=args.base, head=args.head)
    except ValueError as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    for hit in hits:
        print(f"{hit.file}:{hit.line}: looks like a {hit.kind}; remove it and rotate it")
    if hits:
        sys.exit(1)
    print("No secret-looking values added.")
