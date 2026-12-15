"""Turns a service's Outcome into printed lines and an exit code: the only place they meet.

Every harness command ends through `finish`, so where output goes (stdout or stderr) and how a
command exits is decided in one place instead of in each service.
"""

import sys
from typing import NoReturn

from vidhi.core.outcome import Outcome


def show(outcome: Outcome) -> None:
    """Print each line in order, errors to stderr and the rest to stdout."""
    for line in outcome.lines:
        print(line.text, file=sys.stderr if line.error else sys.stdout)


def finish(outcome: Outcome) -> NoReturn:
    """Print the outcome's lines, then exit with its code."""
    show(outcome)
    sys.exit(outcome.code)


def fail(message: object, code: int) -> NoReturn:
    """Print one error message to stderr and exit with this code (a setup or usage problem)."""
    print(message, file=sys.stderr)
    sys.exit(code)
