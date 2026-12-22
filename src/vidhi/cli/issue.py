"""harness-issue: the command the terminal interview creates its issues with.

harness-issue create --title T [--label L]... [--milestone N]   (the body on standard input)
"""

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TextIO

from vidhi.core.outcome import Outcome
from vidhi.services.create_issue import ClientFor


def run_issue(
    argv: Sequence[str],
    *,
    stdin: TextIO,
    environ: Mapping[str, str],
    folder: Path,
    client: ClientFor,
) -> Outcome:
    """Create the issue the words ask for and say what happened."""
    raise NotImplementedError
