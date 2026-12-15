"""Secret values: masking what the harness posts, and the PR scan (spec 001 AC27, AC28).

The guard (port 2) stops agents from reading secret files. This module is the backstop for a
value that got out anyway: every comment the harness posts is masked, and `harness-secret-scan`
fails a PR whose added lines hold a value that looks like a secret.

The patterns are well-known formats only (private key blocks, GitHub, Anthropic, AWS and Slack
tokens), so ordinary text is never touched. No new tool: gitleaks would be new tech (ADR 0003,
section 3 amendments). GitHub push protection is an extra layer where the repository has it.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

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
