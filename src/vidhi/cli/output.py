"""Prints what a command has to say and ends it with its exit code."""

import io
import sys
from typing import NoReturn

from vidhi.core.outcome import Outcome


def keep_printing() -> None:
    """Stop a console that cannot show a character from crashing the command."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")


def show(outcome: Outcome) -> None:
    """Print each line in order, errors to stderr and the rest to stdout."""
    keep_printing()
    for line in outcome.lines:
        print(line.text, file=sys.stderr if line.error else sys.stdout)


def finish(outcome: Outcome) -> NoReturn:
    """Print the outcome's lines, then exit with its code."""
    show(outcome)
    sys.exit(outcome.code)


def fail(message: object, code: int) -> NoReturn:
    """Print one error message to stderr and exit with this code (a setup or usage problem)."""
    keep_printing()
    print(message, file=sys.stderr)
    sys.exit(code)
