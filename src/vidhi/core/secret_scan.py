"""Secret values: masking what the harness posts, and the PR scan (spec 001 AC27, AC28).

The guard (port 2) stops agents from reading secret files. This module is the backstop for a
value that got out anyway: every comment the harness posts is masked, and `harness-secret-scan`
fails a PR whose added lines hold a value that looks like a secret.

The patterns are well-known formats only (private key blocks, GitHub, Anthropic, AWS and Slack
tokens), so ordinary text is never touched. No new tool: gitleaks would be new tech (ADR 0003,
section 3 amendments). GitHub push protection is an extra layer where the repository has it.
"""

import argparse
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from vidhi.adapters.git import diff_text, lines

# Each pattern matches the whole secret, so mask() can replace exactly that span. Token prefixes
# are not tied to a word boundary, because a token glued to other text (tok_ghp_..., xghp_...) is
# still a token; their long fixed tails keep ordinary text from matching. AWS keys are short, so
# they must not touch other letters or digits on either side.
SECRET_VALUES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "private key",
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----"
            r"(?:.*?-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|.*)",
            re.DOTALL,
        ),
    ),
    (
        "GitHub token",
        re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})"),
    ),
    ("Anthropic key", re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("AWS access key", re.compile(r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Z0-9])")),
    ("Slack token", re.compile(r"xox[abprs]-[A-Za-z0-9-]{10,}")),
)
MASK = "[masked]"


@dataclass(frozen=True)
class SecretHit:
    """Where a secret-looking value was added: file, line and kind; never the value itself."""

    file: str
    line: int
    kind: str


def mask(text: str, known: Iterable[str] = ()) -> str:
    """The text with every value that looks like a secret replaced by [masked] (AC28).

    Why: a secret that reaches a PR comment is public to everyone who can read the PR, and the
    edit history keeps it after a fix. Masking before posting means it never gets there.

    known adds exact values the caller holds (its own token), which may not match any pattern;
    values shorter than 8 characters are skipped so that masking cannot eat ordinary words.
    """
    for value in known:
        if len(value) >= 8:
            text = text.replace(value, MASK)
    for _, pattern in SECRET_VALUES:
        text = pattern.sub(MASK, text)
    return text


def scan_added_lines(repo: Path, *, base: str, head: str) -> list[SecretHit]:
    """Every line the PR adds (from where it left base, to head) that holds a secret-looking value
    (AC27).

    How: read the diff through vidhi.adapters.git, which resolves both commits first (so a value such
    as "--output=x" is refused) and reads any file name and any line correctly; test each added
    line against the patterns, and keep the file, line and kind only. Removed lines are skipped:
    taking a secret out is the fix, not the problem.
    """
    diff = diff_text(repo, base, head, from_merge_base=True)
    hits: list[SecretHit] = []
    for line in lines(diff):
        if not line.added:
            continue
        for kind, pattern in SECRET_VALUES:
            if pattern.search(line.text):
                hits.append(SecretHit(line.file, line.number, kind))
                break
    return hits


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
    except (ValueError, subprocess.CalledProcessError) as error:
        print(f"Secret scan could not read the diff: {error}", file=sys.stderr)
        sys.exit(2)
    for hit in hits:
        print(f"{hit.file}:{hit.line}: looks like a {hit.kind}; remove it and rotate it")
    if hits:
        sys.exit(1)
    print("No secret-looking values added.")
