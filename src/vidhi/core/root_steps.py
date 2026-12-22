"""The root step of a finding: the step where the mistake behind it was made.

A reviewer names it when raising the finding, and an approver can correct it with
`/root <id> <step>` in a PR comment.
"""

import re
from dataclasses import dataclass

# The steps a mistake can start in. "unknown" is also what a finding gets when none is named.
ROOT_STEPS = ("spec", "design", "plan", "tests", "code", "unknown")

# Who set the root step of a finding.
BY_REVIEWER = "reviewer"
BY_APPROVER = "approver"

# "/root" at the start of a comment, then the finding id and the step. Either may be missing.
ROOT_COMMAND = re.compile(r"\A\s*/root(?![\w-])\s*(\S*)\s*(\S*)")


@dataclass(frozen=True)
class RootCommand:
    """One `/root` comment, read: the finding id and the step it names ("" when left out)."""

    finding_id: str
    step: str


def clean_root_step(value: object) -> str:
    """The step if it is one of ROOT_STEPS, otherwise "unknown"."""
    return value if isinstance(value, str) and value in ROOT_STEPS else "unknown"


def parse_root(body: str) -> RootCommand | None:
    """The `/root` command in a comment, or None when the comment does not start with it."""
    match = ROOT_COMMAND.match(body)
    if match is None:
        return None
    return RootCommand(finding_id=match.group(1), step=match.group(2).lower())
