"""What a harness command has to say and how it ends, kept apart from printing it.

Services build an `Outcome` instead of calling print or sys.exit, so they can be read and tested
as plain functions. Only the cli layer turns an Outcome into output and an exit code
(vidhi.cli.output.finish), which keeps every message on the same stream as before.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Line:
    """One line of output: its text, and whether it belongs on stderr (errors) or stdout."""

    text: str
    error: bool = False


@dataclass
class Outcome:
    """The lines a command prints, in order, and the exit code it ends with.

    It is mutable on purpose: a service adds lines as it goes (`say`, `warn`) and sets the code
    once it knows the result, the way the old code printed as it went.
    """

    code: int = 0
    lines: list[Line] = field(default_factory=list[Line])

    def say(self, text: str) -> None:
        """Add a normal line, for stdout."""
        self.lines.append(Line(text))

    def warn(self, text: str) -> None:
        """Add an error or warning line, for stderr."""
        self.lines.append(Line(text, error=True))

    @property
    def text(self) -> str:
        """All lines joined, stdout and stderr alike; handy for tests and for comments."""
        return "\n".join(line.text for line in self.lines)
