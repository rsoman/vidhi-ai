"""Hides secret values in what the harness posts and finds them in a PR."""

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
    """Replace anything that looks like a secret with [masked]. known lists exact values to hide as
    well.
    """
    for value in known:
        # Very short values are skipped, so ordinary words are not masked.
        if len(value) >= 8:
            text = text.replace(value, MASK)
    for _, pattern in SECRET_VALUES:
        text = pattern.sub(MASK, text)
    return text


# File names that usually hold keys, whatever is inside them. Example files are not meant.
SECRET_FILES = re.compile(
    r"(?:^|/)(?:\.env(?!\.(?:example|sample|template)$)(?:\.[^/]+)?|id_(?:rsa|dsa|ecdsa|ed25519)"
    r"|\.netrc|credentials\.json|[^/]+\.(?:env|pem|p12|pfx|key))$",
    re.IGNORECASE,
)


def secret_kinds(line: str) -> list[str]:
    """The kinds of secret a line of text holds."""
    return [kind for kind, pattern in SECRET_VALUES if pattern.search(line)]
